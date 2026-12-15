import threading
import unittest
from unittest.mock import Mock, patch

import dex
import mic_input
import voice_output


class TimingTests(unittest.TestCase):
    def test_action_does_not_wait_for_audio(self):
        opened = threading.Event()
        results = []

        def say(*args):
            results.append(opened.wait(2))

        def launch(target):
            opened.set()
            return "Launching Calculator."

        with patch("dex.speak", say), patch("desktop.open_target", launch):
            dex.Assistant.answer(Mock(), "open calculator", True)
        self.assertEqual(results, [True])

    def test_continuing_speech_discards_pending_transcript(self):
        decoder = Mock()
        stream = Mock()
        voiced = bytes([0, 16]) * 1600
        quiet = bytes(3200)
        stream.read.side_effect = [
            (x, False) for x in [voiced] * 9 + [quiet] * 4 + [voiced] * 6 + [quiet] * 14
        ]
        with patch("mic_input.webrtcvad.Vad") as vad:
            vad.return_value.is_speech.side_effect = lambda block, rate: any(block)
            pcm, _peak, future = mic_input.record_command(
                stream, threading.Event(), lambda _: None, decoder=decoder
            )
        self.assertIsNone(future)
        decoder.submit.return_value.cancel.assert_called_once()
        self.assertIn(quiet * 4 + voiced * 6, pcm)

    def test_renderer_follows_energy(self):
        try:
            from orb3d import Orbit

            orb = Orbit()
        except Exception as exc:
            self.skipTest(str(exc))
        idle = orb.frame(240, 1, 0, False)
        active = orb.frame(240, 1, 0.9, True)
        self.assertGreater(sum(active.convert("L").tobytes()), sum(idle.convert("L").tobytes()))
        self.assertNotEqual(orb.frame(240, 2, 0, False).tobytes(), idle.tobytes())

    def test_long_audio_splits(self):
        parts = voice_output.chunks("Ready to go. " + "This is a longer sentence. " * 10)
        self.assertEqual(parts[0], "Ready to go.")
        self.assertGreater(len(parts), 1)

    def test_idle_reminders_skip_database_and_refresh_on_changes(self):
        import time
        from pathlib import Path
        from tempfile import TemporaryDirectory

        import personal

        with TemporaryDirectory() as tmp, patch.object(personal, "DATABASE", Path(tmp) / "test.db"):
            self.assertEqual(personal.due_reminders(), [])
            with patch.object(personal, "database", side_effect=AssertionError("idle DB access")):
                self.assertEqual(personal.due_reminders(), [])
            personal.add_reminder(time.time() - 1, "test")
            self.assertEqual(personal.due_reminders(), ["test"])
            self.assertEqual(personal.due_reminders(), [])
