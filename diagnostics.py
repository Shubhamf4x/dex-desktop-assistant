import io
import wave

import numpy as np

from storage import DATA


def check():
    with (DATA / "diagnostics.txt").open("w", encoding="utf8") as report:

        def passed(name):
            print(name, "OK", file=report, flush=True)

        try:
            import screen_brightness_control
            import sounddevice
            from pycaw.pycaw import AudioUtilities
            from pywinauto import Desktop
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager,
            )
            from winrt.windows.media.ocr import OcrEngine
            from winrt.windows.storage.streams import DataWriter

            if not all(
                (
                    GlobalSystemMediaTransportControlsSessionManager,
                    OcrEngine,
                    DataWriter,
                    Desktop,
                    AudioUtilities,
                    screen_brightness_control,
                    sounddevice,
                )
            ):
                raise RuntimeError("Missing Windows integration")
            passed("Windows integrations")
            from orb3d import Orbit

            renderer = Orbit()
            renderer.frame(320, 0.45, 0.75, True)
            passed("OpenGL")
            from hearing import Replay
            from mic_input import addressed_request, wait_for_wake
            from voice_input import decode_audio
            from voice_output import engine, render

            if engine().get_voices() != ["am_michael"]:
                raise RuntimeError("Unexpected voice bank")
            data = render("Hey Dex, open Calculator.")
            with wave.open(io.BytesIO(data)) as f:
                if f.getframerate() != 24000:
                    raise RuntimeError("Unexpected sample rate")
                raw = np.frombuffer(f.readframes(f.getnframes()), np.int16)
                wave16 = np.interp(np.arange(0, len(raw), 1.5), np.arange(len(raw)), raw).astype(
                    np.int16
                )
            passed("Michael only")
            pcm = bytes(32000) + wave16.tobytes() + bytes(48000)
            pcm += bytes(-len(pcm) % 3200)
            stream = Replay(pcm)
            if not wait_for_wake(stream, stream.end, lambda _: None, lambda: None):
                raise RuntimeError("Wake")
            passed("Hey Dex")
            text = addressed_request(decode_audio(pcm, "standard"))
            if "calculator" not in text.lower():
                raise RuntimeError("Recognition")
            passed("Whisper")
            from local_chat import LocalChat

            chat = LocalChat()
            try:
                if not chat.answer("What is two plus two?", ""):
                    raise RuntimeError("Empty answer")
                passed("Local chat")
            finally:
                chat.close()
        except Exception:
            import traceback

            traceback.print_exc(file=report)
            return 1
        passed("All checks")
        return 0
