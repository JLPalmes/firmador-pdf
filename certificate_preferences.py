import hashlib
import os
from pathlib import Path
import sys
import tempfile


def certificate_fingerprint(cert):
    return hashlib.sha256(cert.dump()).hexdigest()


def preference_path():
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / "Library" / "Application Support"
    return base / "Firmador de PDF" / "certificado-preferido.txt"


def read_preferred_certificate(path):
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""


def save_preferred_certificate(path, fingerprint):
    if not fingerprint:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as file:
            temporary = Path(file.name)
            file.write(fingerprint + "\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def visible_certificates(entries, eligible, preferred, show_all=False):
    if show_all:
        return entries
    if preferred in eligible:
        return [entry for entry in entries if certificate_fingerprint(entry[1]) == preferred]
    return [entry for entry in entries if certificate_fingerprint(entry[1]) in eligible]
