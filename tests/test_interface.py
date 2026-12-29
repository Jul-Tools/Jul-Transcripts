"""Headless validation of GUI helpers; actual native widgets require a display."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from jul_transcripts.interface import completed_progress, ASSETS, MODEL_HINTS

class InterfaceTests(unittest.TestCase):
    def test_error_and_cancellation_do_not_show_complete(self):
        statuses = [SimpleNamespace(status=s) for s in ("Error", "Cancelled")]
        self.assertEqual(completed_progress(statuses, 2), 0)
        statuses.append(SimpleNamespace(status="Completed"))
        self.assertAlmostEqual(completed_progress(statuses, 3), 33.333333, places=4)

    def test_completed_and_skipped_outputs_count(self):
        statuses = [SimpleNamespace(status=s) for s in ("Completed", "Skipped", "No speech")]
        self.assertEqual(completed_progress(statuses, 3), 100)
        self.assertEqual(completed_progress(statuses[:1], 3, 0.5), 50)

    def test_icon_files_present(self):
        png = ASSETS / "jul-transcripts.png"
        ico = ASSETS / "jul-transcripts.ico"
        self.assertEqual(png.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(ico.read_bytes()[:4], b"\x00\x00\x01\x00")
        self.assertTrue((ASSETS / "brand.png").is_file())

    def test_model_sizes_available(self):
        self.assertEqual(set(MODEL_HINTS), {"tiny","base","small","medium","large-v3","turbo"})

if __name__ == "__main__":
    unittest.main()
