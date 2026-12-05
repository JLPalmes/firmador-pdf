import contextlib
import datetime
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from pyhanko.pdf_utils import generic
from pyhanko.pdf_utils.reader import PdfFileReader
from pyhanko.pdf_utils.writer import PageObject, PdfFileWriter
from pyhanko.sign.validation import validate_pdf_signature
from pyhanko_certvalidator import ValidationContext

from core import InstalledSigner, from_pkcs12, identities, sign_pdf


PASSWORD = "fixture-only"


@contextlib.contextmanager
def install_fixture(path, cert):
    if sys.platform == "win32":
        environment = {
            **os.environ,
            "FIRMADOR_TEST_PFX": str(path),
            "FIRMADOR_TEST_PASSWORD": PASSWORD,
            "FIRMADOR_TEST_THUMBPRINT": cert.fingerprint(hashes.SHA1()).hex(),
        }

        def powershell(command):
            subprocess.run(
                ["pwsh.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                check=True, env=environment,
            )

        open_store = (
            "$ErrorActionPreference='Stop'; "
            "$store=[System.Security.Cryptography.X509Certificates.X509Store]::new('My','CurrentUser'); "
            "$store.Open('ReadWrite'); "
        )
        try:
            powershell(
                open_store +
                "$cert=[System.Security.Cryptography.X509Certificates.X509Certificate2]::new("
                "$env:FIRMADOR_TEST_PFX,$env:FIRMADOR_TEST_PASSWORD,'UserKeySet,PersistKeySet'); "
                "try { $store.Add($cert) } finally { $cert.Dispose(); $store.Dispose() }"
            )
            yield
        finally:
            powershell(
                open_store +
                "try { foreach ($cert in $store.Certificates.Find("
                "'FindByThumbprint',$env:FIRMADOR_TEST_THUMBPRINT,$false)) "
                "{ $store.Remove($cert); $cert.Dispose() } } finally { $store.Dispose() }"
            )
    elif sys.platform == "darwin":
        keychain = str(path.with_name("test-signing.keychain-db"))

        def security(*args):
            return subprocess.check_output(["security", *args], text=True)

        import shlex
        previous = shlex.split(security("list-keychains", "-d", "user"))
        security("create-keychain", "-p", PASSWORD, keychain)
        try:
            security("unlock-keychain", "-p", PASSWORD, keychain)
            security("list-keychains", "-d", "user", "-s", keychain, *previous)
            # This identity is generated solely for this disposable runner.
            security("import", str(path), "-k", keychain, "-P", PASSWORD, "-A")
            yield
        finally:
            security("list-keychains", "-d", "user", "-s", *previous)
            security("delete-keychain", keychain)
    else:
        raise unittest.SkipTest("Native stores require Windows or macOS.")


class SigningTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "Documento original.pdf"
        writer = PdfFileWriter()
        stream = writer.add_object(generic.StreamObject(stream_data=b""))
        writer.insert_page(PageObject(stream, (0, 0, 300, 300)))
        with self.source.open("wb") as file:
            writer.write(file)
        self.original = self.source.read_bytes()

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Firmador CI")])
        self.cert = (
            x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
            .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ), critical=True)
            .sign(key, hashes.SHA256())
        )
        self.der = self.cert.public_bytes(serialization.Encoding.DER)
        self.pfx = self.root / "Copia de prueba.pfx"
        # The macOS security CLI requires a compatible PKCS#12 encoding.
        encryption = (
            serialization.PrivateFormat.PKCS12.encryption_builder()
            .key_cert_algorithm(pkcs12.PBES.PBESv1SHA1And3KeyTripleDESCBC)
            .hmac_hash(hashes.SHA1())
            .build(PASSWORD.encode())
        )
        self.pfx.write_bytes(pkcs12.serialize_key_and_certificates(
            b"Firmador CI", key, self.cert, None,
            encryption,
        ))

    def check_signature(self, signed):
        from asn1crypto.x509 import Certificate
        with signed.open("rb") as file:
            signatures = PdfFileReader(file).embedded_signatures
            self.assertEqual(len(signatures), 1)
            signature = signatures[0]
            self.assertEqual(signature.sig_object["/SubFilter"], "/ETSI.CAdES.detached")
            self.assertEqual(signature.signer_cert.dump(), self.der)
            result = validate_pdf_signature(
                signature, signer_validation_context=ValidationContext(
                    trust_roots=[Certificate.load(self.der)], allow_fetching=False
                )
            )
            self.assertTrue(result.intact)
            self.assertTrue(result.valid)
            self.assertTrue(result.trusted)
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_pkcs12_and_existing_output(self):
        signer = from_pkcs12(self.pfx, PASSWORD)
        signed = self.root / "Documento firmado.pdf"
        sign_pdf(self.source, signed, signer)
        self.check_signature(signed)
        existing = signed.read_bytes()
        with self.assertRaises(FileExistsError):
            sign_pdf(self.source, signed, signer)
        self.assertEqual(signed.read_bytes(), existing)

    def test_pkcs12_rejects_bad_password(self):
        with self.assertRaises(ValueError):
            from_pkcs12(self.pfx, "wrong")

    def test_installed_certificate(self):
        with install_fixture(self.pfx, self.cert):
            identity = next(item for item in identities() if item[1].dump() == self.der)
            signed = self.root / "Firmado con certificado instalado.pdf"
            sign_pdf(self.source, signed, InstalledSigner(identity))
            self.check_signature(signed)
