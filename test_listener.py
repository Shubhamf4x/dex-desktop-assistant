import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import dex
import mic_input
import voice_input


class ListenerTests(unittest.TestCase):
    def test_late_microphone_with_new_number(self):
        default = "2 · Intel"
        saved = "2 · NVIDIA Broadcast"
        late = "1 · NVIDIA Broadcast"
        self.assertEqual(mic_input.preferred_input([default], default, saved), default)
        self.assertEqual(mic_input.preferred_input([late, default], default, saved), late)

    @patch("dex.decode_audio")
    def test_before_greeting(self, decode):
        app = Mock(awake=False)
        app.closing.is_set.return_value = False
        decode.return_value = "Hey Dex, open Calculator."
        dex.Assistant.process_audio(app, bytes(32000), -24, False, hands_free=True)
        app.answer.assert_called_once_with("open Calculator.", False)
        app.answer.reset_mock()
        for text in ("Hey Alex, open Calculator.", "Hey Dex, time to wake up."):
            decode.return_value = text
            dex.Assistant.process_audio(app, bytes(32000), -24, False, hands_free=True)
        app.answer.assert_not_called()
        self.assertEqual(app.events.put.call_args.args[0][0], "awaken")

    @patch("dex.decode_audio", return_value="Hey Dex, open Calculator.")
    def test_weak_greeting_cannot_run_commands(self, decode):
        app = Mock()
        app.closing.is_set.return_value = False
        dex.Assistant.process_audio(app, bytes(32000), -24, True, True, True)
        decode.assert_called_once()
        app.answer.assert_not_called()

    @patch("voice_input.filtered_audio", return_value=bytes(32000))
    @patch("voice_input.decode", side_effect=[("unclear", 0.52), ("open Spotify", 0.91)])
    def test_noise_retry_uses_separate_temporary_file(self, decode, filtered):
        with TemporaryDirectory() as folder, patch.object(voice_input, "MODELS", Path(folder)):
            (Path(folder) / "gtcrn_simple.onnx").touch()
            pcm = bytes(range(256)) * 125
            self.assertEqual(voice_input.decode_audio(pcm), "open Spotify")
            filtered.assert_called_once_with(pcm)
            self.assertEqual(decode.call_count, 2)
            original, retry = [call.args[0] for call in decode.call_args_list]
            self.assertNotEqual(original, retry)
            self.assertFalse(original.parent.exists())

    @patch("dex.decode_audio")
    def test_weak_detection_needs_explicit_address(self, decode):
        app = Mock()
        app.closing.is_set.return_value = False
        for text in (
            "open Calculator",
            "Dex, open Calculator",
            "Hey Alex, open Calculator",
            "somebody said hey dex open Calculator",
            "Hey guys",
        ):
            decode.return_value = text
            dex.Assistant.process_audio(app, bytes(32000), -24, False, True, "verify")
        app.answer.assert_not_called()
        decode.return_value = "Hey Dex, open Calculator"
        dex.Assistant.process_audio(app, bytes(32000), -24, False, True, "verify")
        app.answer.assert_called_once_with("open Calculator", False)
