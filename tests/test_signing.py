import base64
import contextlib
import datetime
import os
from pathlib import Path
import re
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
import pypdfium2 as pdfium

from certificate_preferences import (
    certificate_fingerprint, read_preferred_certificate, save_preferred_certificate,
    visible_certificates,
)
from core import HybridPdfError, InstalledSigner, from_pkcs12, identities, signing_exclusion, sign_pdf
from preview import pdf_rectangle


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


def hybrid_pdf():
    content = bytearray(b"%PDF-1.5\n")
    offsets = []
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] /Resources << >> >>",
    )
    for number, body in enumerate(objects, 1):
        offsets.append(len(content))
        content.extend(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    supplemental = len(content)
    entry = b"\x01" + supplemental.to_bytes(4, "big") + b"\x00\x00"
    content.extend(
        b"4 0 obj\n<< /Type /XRef /Size 5 /Index [4 1] /W [1 4 2] /Length 7 >>\n"
        b"stream\n" + entry + b"\nendstream\nendobj\n"
    )
    table = len(content)
    content.extend(b"xref\n0 5\n0000000000 65535 f \n")
    for offset in (*offsets, supplemental):
        content.extend(f"{offset:010d} 00000 n \n".encode())
    content.extend(
        f"trailer\n<< /Size 5 /Root 1 0 R /XRefStm {supplemental} >>\n"
        f"startxref\n{table}\n%%EOF\n".encode()
    )
    return bytes(content)


class SigningTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "Documento original.pdf"
        writer = PdfFileWriter()
        stream = writer.add_object(generic.StreamObject(stream_data=b""))
        writer.insert_page(PageObject(stream, (0, 0, 300, 300)))
        writer.insert_page(PageObject(stream, (0, 0, 300, 300)), after=0)
        with self.source.open("wb") as file:
            writer.write(file)
        self.original = self.source.read_bytes()

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([
            x509.NameAttribute(x509.NameOID.COMMON_NAME, "Firmador CI"),
            x509.NameAttribute(x509.NameOID.GIVEN_NAME, "Firmador"),
            x509.NameAttribute(x509.NameOID.SURNAME, "CI"),
        ])
        self.key = key
        self.cert_builder = (
            x509.CertificateBuilder().issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1))
            .not_valid_after(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=False, decipher_only=False,
            ), critical=True)
        )
        self.cert = self.cert_builder.subject_name(name).sign(key, hashes.SHA256())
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

    def check_signature(self, signed, *, strict=True):
        from asn1crypto.x509 import Certificate
        with signed.open("rb") as file:
            signatures = PdfFileReader(file, strict=strict).embedded_signatures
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
        signed.write_bytes(b"previous contents")
        sign_pdf(self.source, signed, signer, replace_existing=True)
        self.check_signature(signed)
        with self.assertRaises(ValueError):
            sign_pdf(self.source, self.source, signer, replace_existing=True)
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_failed_signature_preserves_confirmed_destination(self):
        from unittest.mock import patch
        signer = from_pkcs12(self.pfx, PASSWORD)
        signed = self.root / "Documento firmado.pdf"
        signed.write_bytes(b"previous contents")
        with patch("core.signers.PdfSigner.sign_pdf", side_effect=RuntimeError("test failure")):
            with self.assertRaises(RuntimeError):
                sign_pdf(self.source, signed, signer, replace_existing=True)
        self.assertEqual(signed.read_bytes(), b"previous contents")

    def test_hybrid_pdf_requires_approval_and_preserves_input(self):
        self.original = hybrid_pdf()
        self.source.write_bytes(self.original)
        signed = self.root / "Híbrido firmado.pdf"
        signer = from_pkcs12(self.pfx, PASSWORD)
        with self.assertRaises(HybridPdfError):
            sign_pdf(self.source, signed, signer)
        self.assertFalse(signed.exists())
        sign_pdf(self.source, signed, signer, allow_hybrid=True)
        self.check_signature(signed, strict=False)

    def test_pkcs12_rejects_bad_password(self):
        with self.assertRaises(ValueError):
            from_pkcs12(self.pfx, "wrong")

    def test_visible_signature_uses_selected_page_and_rectangle(self):
        signed = self.root / "Firma visible.pdf"
        signer = from_pkcs12(self.pfx, PASSWORD)
        with pdfium.PdfDocument(self.source) as document:
            page = document[1]
            bitmap = page.render(scale=1)
            try:
                box = pdf_rectangle(bitmap.get_posconv(page), (30, 240), (260, 275))
                self.assertEqual(box, (30, 25, 260, 60))
            finally:
                bitmap.close()
            page.set_rotation(90)
            bitmap = page.render(scale=1)
            try:
                converter = bitmap.get_posconv(page)
                self.assertEqual(pdf_rectangle(converter, converter.to_bitmap(30, 25),
                                               converter.to_bitmap(260, 60)), box)
            finally:
                bitmap.close()
        sign_pdf(self.source, signed, signer, placement=(1, box))
        self.check_signature(signed)
        with signed.open("rb") as file:
            reader = PdfFileReader(file)
            widget = reader.embedded_signatures[0].sig_field
            second_page = reader.root["/Pages"]["/Kids"][1].get_object()
            self.assertEqual(len(second_page["/Annots"]), 1)
            self.assertEqual(tuple(widget["/Rect"]), box)
            appearance = widget["/AP"]["/N"].data
            appearance = re.sub(rb"\\([0-7]{3})", lambda match: bytes([int(match[1], 8)]), appearance)
            lines = re.findall(rb"\(([^()]*)\) Tj", appearance)
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[:2], [b"Firmado por", b"Firmador CI"])
            self.assertRegex(lines[2], rb"^el \d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2} [+-]\d{4}$")

    def test_installed_selector_lists_rsa_identities_regardless_of_profile(self):
        from unittest.mock import patch
        personal_subject = self.cert.subject
        organization = x509.Name([x509.NameAttribute(x509.NameOID.ORGANIZATION_NAME, "Example")])
        machine = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Device 01")])
        common_name_only = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Persona CI")])
        variants = (
            ("personal", personal_subject, "1.3.6.1.4.1.5734.3.10.1", False),
            ("personal-cn", common_name_only, "1.3.6.1.4.1.5734.3.10.1", False),
            ("representative", personal_subject, "1.3.6.1.4.1.5734.3.21.1.0", False),
            ("organization", organization, None, False),
            ("machine", machine, None, False),
            ("server", personal_subject, None, True),
        )
        lines = []
        for identifier, subject, policy, server in variants:
            builder = self.cert_builder.subject_name(subject)
            if policy:
                builder = builder.add_extension(x509.CertificatePolicies([
                    x509.PolicyInformation(x509.ObjectIdentifier(policy), None)
                ]), critical=False)
            if server:
                builder = builder.add_extension(x509.ExtendedKeyUsage([
                    x509.oid.ExtendedKeyUsageOID.SERVER_AUTH
                ]), critical=False)
            cert = builder.sign(self.key, hashes.SHA256())
            encoded = base64.b64encode(cert.public_bytes(serialization.Encoding.DER))
            lines.append(identifier.encode("ascii") + b" " + encoded)
        with patch("core.native_command", return_value=b"\n".join(lines)):
            entries = list(identities())
            self.assertEqual(
                [identifier for identifier, _ in entries],
                [identifier for identifier, _, _, _ in variants],
            )
        eligible = {certificate_fingerprint(cert) for _, cert in entries if signing_exclusion(cert) is None}
        filtered = visible_certificates(entries, eligible, "")
        self.assertIn("machine", [identifier for identifier, _ in filtered])
        self.assertNotIn("server", [identifier for identifier, _ in filtered])
        cert = filtered[0][1]
        with patch.object(type(cert), "key_usage_value", None):
            self.assertIsNone(signing_exclusion(cert))
        from asn1crypto.x509 import KeyUsage
        with patch.object(type(cert), "key_usage_value", KeyUsage({"key_encipherment"})):
            self.assertEqual(signing_exclusion(cert), "Sin uso de firma")
        future = datetime.datetime(9999, 1, 1, tzinfo=datetime.timezone.utc)
        self.assertTrue(all(signing_exclusion(cert, now=future) == "Caducado" for _, cert in filtered))
        preferred = certificate_fingerprint(filtered[0][1])
        settings = self.root / "settings" / "preferred.txt"
        save_preferred_certificate(settings, preferred)
        self.assertEqual(read_preferred_certificate(settings), preferred)
        self.assertEqual(visible_certificates(entries, eligible, preferred), filtered[:1])
        self.assertEqual(visible_certificates(entries, eligible, preferred, show_all=True), entries)
        self.assertEqual(visible_certificates(entries, eligible, "missing"), filtered)
        save_preferred_certificate(settings, "")
        self.assertEqual(read_preferred_certificate(settings), "")

    def test_device_registration_credential_is_excluded_from_signing_filter(self):
        from asn1crypto.x509 import Certificate
        builder = (
            x509.CertificateBuilder().subject_name(self.cert.subject)
            .public_key(self.key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(self.cert.not_valid_before_utc)
            .not_valid_after(self.cert.not_valid_after_utc)
        )
        issuer = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "MS-Organization-Access")])
        certificate = builder.issuer_name(issuer).sign(self.key, hashes.SHA256())
        parsed = Certificate.load(certificate.public_bytes(serialization.Encoding.DER))
        self.assertEqual(signing_exclusion(parsed), "Autenticación de dispositivo Microsoft")
        authentication = builder.issuer_name(self.cert.subject).add_extension(
            x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False
        ).sign(self.key, hashes.SHA256())
        parsed = Certificate.load(authentication.public_bytes(serialization.Encoding.DER))
        self.assertEqual(signing_exclusion(parsed), "Credencial autofirmada de autenticación")

    def test_installed_certificate(self):
        with install_fixture(self.pfx, self.cert):
            identity = next(item for item in identities() if item[1].dump() == self.der)
            signed = self.root / "Firmado con certificado instalado.pdf"
            sign_pdf(self.source, signed, InstalledSigner(identity))
            self.check_signature(signed)
