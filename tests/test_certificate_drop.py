from pathlib import Path
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import App


class CertificateDropTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.certificate = Path(directory.name) / "Mi certificado.PFX"
        self.certificate.touch()
        self.app = App.__new__(App)
        self.app.window = SimpleNamespace(tk=tk.Tcl(), grab_current=lambda: None)
        self.app.job = None
        self.app.mode = Mock()
        self.app.mode.get.return_value = "file"
        self.app.certificate_path = None
        self.app.certificate_label = Mock()
        self.app.status = Mock()
        self.app.open_source = Mock(return_value=True)

    def test_drop_accepts_certificate_with_spaces_and_pfx_uppercase(self):
        event = SimpleNamespace(data="{" + self.certificate.as_posix() + "}")
        self.assertEqual(self.app.drop_source(event), "copy")
        self.assertEqual(self.app.certificate_path, self.certificate)
        self.app.certificate_label.set.assert_called_once_with(self.certificate.name)
        self.app.open_source.assert_not_called()

    def test_certificate_does_not_replace_installed_mode_or_pdf(self):
        self.app.mode.get.return_value = "installed"
        event = SimpleNamespace(data="{" + self.certificate.as_posix() + "}")
        self.assertEqual(self.app.drop_source(event), "refuse_drop")
        self.assertIsNone(self.app.certificate_path)
        self.app.open_source.assert_not_called()
        self.assertEqual(self.app.drop_source(SimpleNamespace(data="{Mi documento.pdf}")), "copy")
        self.app.open_source.assert_called_once_with(Path("Mi documento.pdf"))

    def test_open_certificate_uses_the_same_selection_state(self):
        with patch("app.filedialog.askopenfilename", return_value=str(self.certificate)):
            self.assertEqual(self.app.choose_certificate(), self.certificate)
        self.assertEqual(self.app.certificate_path, self.certificate)
