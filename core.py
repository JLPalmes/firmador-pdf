import base64
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from asn1crypto import x509
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign import fields, signers
from pyhanko.stamp import TextStampStyle

FNMT_PERSONAL_POLICY = "1.3.6.1.4.1.5734.3.10.1"
FNMT_POLICY_PREFIX = "1.3.6.1.4.1.5734."


def certificate_name(cert):
    return cert.subject.native.get("common_name") or cert.subject.human_friendly


def certificate_rejection(cert):
    if cert.ca:
        return "certificado de autoridad"
    if cert.public_key.algorithm != "rsa":
        return "clave no compatible con la firma desde el almacén"
    validity = cert["tbs_certificate"]["validity"]
    if not validity["not_before"].native <= datetime.now(timezone.utc) <= validity["not_after"].native:
        return "certificado caducado o aún no vigente"
    usage = cert.key_usage_value
    if usage is not None and not {"digital_signature", "non_repudiation"} & usage.native:
        return "certificado sin permiso de firma"
    extended_usage = cert.extended_key_usage_value
    if extended_usage is not None and "server_auth" in extended_usage.native:
        return "certificado de servidor"
    policies = {
        policy["policy_identifier"].dotted for policy in (cert.certificate_policies_value or ())
    }
    fnmt_policies = {policy for policy in policies if policy.startswith(FNMT_POLICY_PREFIX)}
    if fnmt_policies:
        # The explicit profile takes precedence over how the holder name is encoded.
        return None if fnmt_policies == {FNMT_PERSONAL_POLICY} else "perfil FNMT distinto de persona física"
    subject = cert.subject.native
    if any(key in subject for key in ("organization_name", "organization_identifier", "2.5.4.97")):
        return "certificado de organización"
    if not subject.get("given_name") or not subject.get("surname"):
        return "perfil personal sin identificar"
    return None


def native_command(*args, data=None):
    if sys.platform == "win32":
        name = "WindowsIdentity.exe"
    elif sys.platform == "darwin":
        name = "MacIdentity"
    else:
        raise RuntimeError("El almacén del sistema requiere Windows o macOS.")
    helper = Path(__file__).resolve().with_name(name)
    result = subprocess.run(
        [str(helper), *args], input=data, capture_output=True, check=False,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    if result.returncode:
        raise RuntimeError("El sistema no pudo acceder al certificado o autorizar la firma.")
    return result.stdout


def identities(rejections=None):
    for line in native_command("list").splitlines():
        identifier, encoded = line.split()
        cert = x509.Certificate.load(base64.b64decode(encoded, validate=True))
        reason = certificate_rejection(cert)
        if reason is None:
            yield identifier.decode("ascii"), cert
        elif rejections is not None:
            rejections[reason] += 1


class InstalledSigner(signers.Signer):
    def __init__(self, identity):
        self.identifier, cert = identity
        super().__init__(signing_cert=cert, embed_roots=False)

    async def async_sign_raw(self, data, digest_algorithm, dry_run=False):
        if digest_algorithm.lower() != "sha256":
            raise ValueError("El certificado instalado requiere SHA-256.")
        if dry_run:
            modulus = self.signing_cert.public_key["public_key"].parsed["modulus"].native
            return bytes((modulus.bit_length() + 7) // 8)
        return base64.b64decode(
            native_command("sign", self.identifier, data=data).strip(), validate=True
        )


def from_pkcs12(path, password):
    signer = signers.SimpleSigner.load_pkcs12(pfx_file=path, passphrase=password.encode("utf-8"))
    if signer is None:
        raise ValueError("Revisa la contraseña y comprueba que la copia incluye la clave privada.")
    return signer


class HybridPdfError(ValueError):
    """The document requires explicit approval for hybrid parsing."""


def sign_pdf(source, destination, signer, *, placement=None, allow_hybrid=False):
    source, destination = Path(source), Path(destination)
    if destination.exists():
        raise FileExistsError("Elige un nombre de salida que no exista.")
    temporary = None
    try:
        with source.open("rb") as original:
            writer = IncrementalPdfFileWriter(original, strict=not allow_hybrid)
            if not allow_hybrid and writer.prev.xrefs.hybrid_xrefs_present:
                raise HybridPdfError()
            if writer.security_handler is not None:
                raise ValueError("El PDF está protegido. Selecciona una copia accesible.")
            existing = {name for name, *_ in fields.enumerate_sig_fields(writer)}
            name = "Firma"
            index = 1
            while name in existing:
                index += 1
                name = f"Firma{index}"
            metadata = signers.PdfSignatureMetadata(
                field_name=name, md_algorithm="sha256",
                subfilter=fields.SigSeedSubFilter.PADES,
            )
            signer_options = {}
            appearance = None
            if placement is not None:
                page, box = placement
                signer_options = {
                    "new_field_spec": fields.SigFieldSpec(name, on_page=page, box=box),
                    "stamp_style": TextStampStyle(
                        stamp_text="Firmado por %(holder)s\nel %(ts)s",
                        timestamp_format="%d/%m/%Y %H:%M:%S %z",
                        border_width=0,
                    ),
                }
                appearance = {"holder": certificate_name(signer.signing_cert)}
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as output:
                temporary = Path(output.name)
                signers.PdfSigner(metadata, signer=signer, **signer_options).sign_pdf(
                    writer, output=output, appearance_text_params=appearance
                )
        # Hard linking publishes only the complete PDF and fails if another writer
        # has already created the destination.
        os.link(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
