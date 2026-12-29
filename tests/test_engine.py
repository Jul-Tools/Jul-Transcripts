import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace as NS
import unittest

from jul_transcripts import Settings, Transcriber, discover_media, output_paths, timestamp


def mock_factory(*args, **kwargs):
    return NS(transcribe=lambda *a, **kw: (
        iter([NS(start=0.25, end=1.75, text=" Hello world! "),
              NS(start=2.0, end=3.5, text=" Second segment. ")]),
        NS(duration=4.0, language="en", language_probability=0.99),
    ))


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.first = self.root / "recording.mp4"
        self.first.write_bytes(b"fake file")
        self.other = self.root / "nested" / "recording.mov"
        self.other.parent.mkdir()
        self.other.write_bytes(b"fake file")

    def tearDown(self):
        self.tmp.cleanup()

    def test_timestamp(self):
        self.assertEqual(timestamp(3661.125), "01:01:01,125")
        self.assertEqual(timestamp(-1), "00:00:00,000")

    def test_discovery_deduplicates_and_expands(self):
        self.assertEqual(set(discover_media([self.first, self.root])), {self.first, self.other})
        with self.assertRaises(ValueError):
            discover_media([self.root / "missing.mp4"])

    def test_batch_outputs_and_event_progress(self):
        loads = []
        def counted(*a, **kw):
            loads.append((a, kw))
            return mock_factory(*a, **kw)
        events = []
        result = Transcriber(model_factory=counted).run([self.first, self.other], on_event=events.append)
        self.assertEqual([r.status for r in result], ["Completed", "Completed"])
        self.assertEqual(len(loads), 1)
        self.assertEqual(loads[0][1]["compute_type"], "int8")
        for source in [self.first, self.other]:
            outputs = output_paths(source)
            self.assertEqual(outputs["srt"].parent, source.parent / "Jul-Transcripts")
            self.assertIn("00:00:00,250 --> 00:00:01,750", outputs["srt"].read_text())
            self.assertEqual(outputs["txt"].read_text(), "Hello world!\nSecond segment.\n")
            meta = json.loads(outputs["json"].read_text())
            self.assertEqual(meta["language"], "en")
            self.assertEqual(len(meta["segments"]), 2)
        self.assertEqual(events[-1].overall, 1.0)
        self.assertTrue(all(a.overall <= b.overall for a, b in zip(events, events[1:])))

    def test_selected_formats_only(self):
        result = Transcriber(Settings(formats=("txt",)), model_factory=mock_factory).transcribe(self.first)
        self.assertEqual(result.status, "Completed")
        paths = output_paths(self.first)
        self.assertTrue(paths["txt"].is_file())
        self.assertFalse(paths["srt"].exists())
        self.assertFalse(paths["json"].exists())
        self.assertEqual(set(result.files), {"txt"})
        self.assertEqual(Transcriber(Settings(formats=("txt",)), model_factory=mock_factory).transcribe(self.first).status, "Skipped")

    def test_no_empty_or_unknown_formats(self):
        for values in [(), ("pdf",)]:
            with self.assertRaises(ValueError):
                Settings(formats=values)

    def test_only_selected_files_are_overwritten(self):
        t = Transcriber(model_factory=mock_factory)
        t.transcribe(self.first)
        paths = output_paths(self.first)
        previous_srt = paths["srt"].read_bytes()
        previous_json = paths["json"].read_bytes()
        Transcriber(Settings(overwrite=True, formats=("txt",)), model_factory=mock_factory).transcribe(self.first)
        self.assertEqual(paths["srt"].read_bytes(), previous_srt)
        self.assertEqual(paths["json"].read_bytes(), previous_json)

    def test_no_collision_for_matching_stems(self):
        another = self.root / "recording.mov"
        another.touch()
        self.assertNotEqual(output_paths(self.first)["srt"], output_paths(another)["srt"])

    def test_skip_complete_and_overwrite(self):
        self.assertEqual(Transcriber(model_factory=mock_factory).transcribe(self.first).status, "Completed")
        outputs = output_paths(self.first)
        outputs["txt"].write_text("manual edit")
        def fail_if_loaded(*args, **kwargs):
            self.fail("Model should not load for a skipped recording.")
        self.assertEqual(Transcriber(model_factory=fail_if_loaded).transcribe(self.first).status, "Skipped")
        self.assertEqual(outputs["txt"].read_text(), "manual edit")
        r = Transcriber(Settings(overwrite=True), model_factory=mock_factory).transcribe(self.first)
        self.assertEqual(r.status, "Completed")
        self.assertIn("Hello world!", outputs["txt"].read_text())

    def test_partial_output_is_protected(self):
        path = output_paths(self.first)["srt"]
        path.parent.mkdir()
        path.write_text("Do not delete me")
        result = Transcriber(model_factory=mock_factory).transcribe(self.first)
        self.assertEqual(result.status, "Error")
        self.assertEqual(path.read_text(), "Do not delete me")

    def test_changed_source_requires_overwrite(self):
        t = Transcriber(model_factory=mock_factory)
        self.assertEqual(t.transcribe(self.first).status, "Completed")
        self.first.write_bytes(b"new content")
        self.assertEqual(t.transcribe(self.first).status, "Error")

    def test_no_speech(self):
        def silent(*a, **kw):
            return NS(transcribe=lambda *a, **kw: (iter([]), NS(duration=4, language="en")))
        r = Transcriber(model_factory=silent).transcribe(self.first)
        self.assertEqual(r.status, "No speech")
        self.assertEqual(output_paths(self.first)["srt"].read_bytes(), b"")
        self.assertEqual(Transcriber(model_factory=silent).transcribe(self.first).status, "Skipped")

    def test_cancellation_during_inference_leaves_no_outputs(self):
        cancel = threading.Event()
        def segments():
            yield NS(start=0, end=1, text="hello")
            cancel.set()
            yield NS(start=1, end=2, text="bye")
        def factory(*a, **kw):
            return NS(transcribe=lambda *a, **kw: (segments(), NS(duration=4, language="en")))
        result = Transcriber(model_factory=factory).run([self.first, self.other], cancel=cancel)
        self.assertEqual([r.status for r in result], ["Cancelled", "Cancelled"])
        self.assertFalse(output_paths(self.first)["srt"].exists())
        self.assertFalse(output_paths(self.other)["srt"].exists())

    def test_per_file_failure_doesnt_stop_batch(self):
        def factory(*a, **kw):
            def transcribe(name, **kwargs):
                if name == str(self.first):
                    raise RuntimeError("simulated decoder failure")
                return mock_factory().transcribe(name, **kwargs)
            return NS(transcribe=transcribe)
        results = Transcriber(model_factory=factory).run([self.first, self.other])
        self.assertEqual([r.status for r in results], ["Error", "Completed"])


if __name__ == "__main__":
    unittest.main()
