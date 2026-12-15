import unittest
from concurrent.futures import Future
from unittest.mock import Mock, patch

import desktop
from dex import Assistant
from local_chat import LocalChat


class AddressTests(unittest.TestCase):
    def setUp(self):
        self.app = Mock()
        self.app.closing.is_set.return_value = False

    def voice(self, text, hands_free=True, reason=False):
        future = Future()
        future.set_result(text)
        Assistant.process_audio(self.app, b"1234", -20, True, hands_free, reason, future)

    @patch("dex.speak")
    def test_every_path_requires_wake(self, speak):
        for hands_free, reason in [(False, False), (True, False), (True, True), (True, "verify")]:
            for phrase in [
                "open Discord",
                "What's up?",
                "Time to wake up",
                "Dex open Discord",
                "Hey Vex, open Discord",
                "Hey guys",
                "Hey Vicks, open Discord",
                "Hi Dex, open Discord",
                "Hey Dexter, open Discord",
                "he said hey dex open Discord",
                "Hey Dex!",
                "Hey Alex, time to wake up",
                "Hey weeks open Discord",
            ]:
                self.voice(phrase, hands_free, reason)
        speak.assert_not_called()
        self.app.answer.assert_not_called()
        self.assertFalse(
            any(
                call.args[0][0] in ("user", "awaken", "reply")
                for call in self.app.events.put.call_args_list
            )
        )

    @patch("dex.speak")
    def test_greeting_never_arms_followup(self, speak):
        self.voice("Hey Dex, time to wake up.")
        speak.assert_called_once()
        self.voice("open discord")
        self.app.answer.assert_not_called()
        self.voice("Hey, DEX! What's up?", False)
        self.app.answer.assert_called_once_with("What's up?", True)

    @patch("desktop.open_target", return_value="Asked Windows to open discord.")
    def test_capabilities_after_discord(self, launch):
        chat = LocalChat()
        question = (
            "So what can you do? What's your capabilities? And how much can you do? "
            "Do you have my Windows Access? And well whatever. Do you have any skills? "
            "What are you based at?"
        )
        with patch.object(chat, "answer", side_effect=AssertionError("Unexpected model call")):
            desktop.respond("open Discord.", chat)
            answer = desktop.respond(question, chat)
            self.assertIn("Windows", answer)
            self.assertIn("Qwen", answer)
            self.assertNotIn("discord", answer)
        launch.assert_called_once_with("discord")
        self.assertEqual(chat.history, [])

    @patch("desktop.open_target")
    def test_model_has_no_action_channel(self, launch):
        chat = LocalChat()
        with (
            patch.object(chat, "start"),
            patch.object(
                chat,
                "request",
                return_value={"choices": [{"message": {"content": "Open Discord"}}]},
            ),
        ):
            desktop.respond("Tell me a joke", chat)
        launch.assert_not_called()
