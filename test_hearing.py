import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import hearing


class HearingTests(unittest.TestCase):
    def test_settings_follow_device(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(hearing, "FILE", Path(tmp) / "profiles.json"),
        ):
            hearing.save("1 · Mic A", {"mode": "clear"})
            self.assertEqual(hearing.profile("2 · Mic A"), {"mode": "clear"})
            self.assertEqual(hearing.profile("1 · Mic B"), {})
            hearing.save("2 · Mic A", None)
            self.assertEqual(hearing.profile("1 · Mic A"), {})

    def test_empty_input(self):
        with self.assertRaises(ValueError):
            hearing.thresholds([bytes(198400)] * 8)

    def test_score(self):
        self.assertEqual(hearing.errors("open LocalSend", "Hey Dex, open local send."), 0)
        self.assertEqual(hearing.errors("open Calculator", "don't open calculator"), 1)
        self.assertEqual(hearing.errors("open Spotify", "open Chrome"), 1)

    @patch("hearing.thresholds", return_value={})
    @patch("mic_input.wait_for_wake", return_value=True)
    @patch("voice_input.recognize")
    def test_independent_check(self, decode, wake, thresholds):
        responses = []
        for i, expected in enumerate(hearing.LINES):
            responses.extend([expected if i != 1 else "", expected if i < 8 else "", ""])
        decode.side_effect = responses
        result = hearing.measure([bytes(3200)] * 10, lambda _: None, threading.Event())
        thresholds.assert_called_once()
        self.assertEqual(wake.call_count, 10)
        self.assertEqual(result["mode"], "clear")
        self.assertEqual(result["before"], 7)
        self.assertEqual(result["after"], 8)
        self.assertEqual(result["after_check"], 0)
        self.assertEqual(result["before_check"], 2)
        self.assertEqual(result["wake_hits"], 10)
        self.assertNotIn("Spotify", str(result))

    def test_pattern_accepts_replay_and_ignores_silence(self):
        import numpy as np

        import wake_pattern

        time = np.arange(14400) / 16000
        signal = (
            (6000 * np.sin(2 * np.pi * (200 * time + 800 * time**2))).astype(np.int16).tobytes()
        )
        pattern = wake_pattern.enroll([signal] * 3, {"speech_db": -26})
        detector = wake_pattern.Matcher(pattern)
        self.assertFalse(detector.match(bytes(3200)))
        self.assertTrue(
            any(detector.match(signal[i : i + 3200]) for i in range(0, len(signal), 3200))
        )
        with self.assertRaises(ValueError):
            wake_pattern.enroll([bytes(32000)] * 3, {})

    def test_profile_reset_deletes_pattern(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(hearing, "FILE", Path(tmp) / "profiles.json"),
        ):
            hearing.save("Mic", {"patterns": [[[1, 2]]]})
            hearing.save("Mic", None)
            self.assertNotIn("patterns", hearing.FILE.read_text())
