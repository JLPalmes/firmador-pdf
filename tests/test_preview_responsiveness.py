import subprocess
import sys
import unittest
from unittest.mock import Mock

from preview import PdfPreview


class PreviewResponsivenessTest(unittest.TestCase):
    def test_importing_app_leaves_pdf_engines_unloaded(self):
        subprocess.run(
            [sys.executable, "-c",
             "import app, sys; assert not {'pyhanko', 'pypdfium2', 'PIL.ImageTk'} & sys.modules.keys()"],
            check=True,
        )

    def test_finishing_selection_only_updates_the_overlay(self):
        preview = PdfPreview.__new__(PdfPreview)
        preview.drag_start = (20, 45)
        preview.index = 0
        preview.bitmap_point = Mock(return_value=(260, 70))
        preview.position = Mock()
        preview.position.to_page.side_effect = lambda x, y: (x, 300 - y)
        preview.render = Mock()
        preview.show_selection = Mock()
        preview.on_selection = Mock()

        preview.finish_selection(object())

        self.assertEqual(preview.placement, (0, (20, 230, 260, 255)))
        preview.render.assert_not_called()
        preview.show_selection.assert_called_once_with()
        preview.on_selection.assert_called_once_with()
