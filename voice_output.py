import io
import logging
import re
import threading
import wave
import winsound
from functools import lru_cache
from pathlib import Path

import numpy as np

PREVIEW = "I'm already awake, genius. Did you want Spotify or Discord?"
MODEL = Path(__file__).resolve().parent / "models"
LOCK = threading.RLock()


@lru_cache(maxsize=1)
def engine():
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    config = ort.SessionOptions()
    config.intra_op_num_threads = 4
    config.add_session_config_entry("session.intra_op.allow_spinning", "0")
    session = ort.InferenceSession(
        str(MODEL / "kokoro-v1.0.int8.onnx"), config, providers=["CPUExecutionProvider"]
    )
    return Kokoro.from_session(session, str(MODEL / "michael.bin"))


def spoken_text(text):

    text = re.sub(r"\bLocalSend\b", "Local Send", text, flags=re.IGNORECASE)
    text = re.sub(r"\bGitHub\b", "Git Hub", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b(GPU|CPU|USB|SSD|RAM|PC|AI|API)\b",
        lambda m: " ".join(m[0]) if m[0] != "RAM" else "ram",
        text,
    )
    text = re.sub(r"(?<=\d)%", " percent", text)
    return re.sub(r"\b0?(\d{1,2}):00\s*([AP])M\b", r"\1 \2 M", text)


@lru_cache(maxsize=32)
def render(text, speed=1.22):
    with LOCK:
        samples, rate = engine().create(
            spoken_text(text), voice="am_michael", speed=speed, lang="en-us"
        )
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError("Invalid voice output")

    audible = np.flatnonzero(np.abs(samples) > 0.003)
    if not len(audible):
        raise ValueError("Silent voice output")
    samples = samples[max(0, audible[0] - int(rate * 0.046)) : audible[-1] + int(rate * 0.095)]
    samples = samples * min(2.0, 0.94 / float(np.max(np.abs(samples))))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setparams((1, 2, rate, 0, "NONE", ""))
        output.writeframes(np.clip(samples * 32768, -32768, 32767).astype("<i2").tobytes())
    return buffer.getvalue()


def warm(playback, lines, closing):
    speed = playback.speed
    for line in lines:
        if closing.is_set() or speed != playback.speed:
            break
        try:
            render(line, speed)
        except Exception as exc:
            logging.getLogger("dex.listener").warning(
                "Michael warmup failed: %s", type(exc).__name__
            )
            break
        closing.wait(0.12)


class Playback:
    def __init__(self):
        self.current = None
        self.speed = 1.22

    def start(self, data):
        import time

        with wave.open(io.BytesIO(data)) as sound:
            rate = sound.getframerate()
            samples = np.frombuffer(sound.readframes(sound.getnframes()), dtype="<i2").astype(
                np.float32
            )
        step = max(1, rate // 40)
        padded = np.pad(samples, (0, (-len(samples)) % step))
        levels = np.sqrt(np.mean(padded.reshape(-1, step) ** 2, axis=1))
        envelope = np.clip(levels / 4200, 0, 1) ** 0.55
        self.current = (time.monotonic(), rate / step, envelope)

    def read(self):
        import time

        current = self.current
        if current is None:
            return False, 0.0
        start, fps, envelope = current
        i = max(0, int((time.monotonic() - start) * fps))
        return True, float(envelope[i]) if i < len(envelope) else 0.0


def chunks(text):
    if len(text) <= 100:
        return [text]
    parts = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        while len(sentence) > 210:
            cut = sentence.rfind(" ", 0, 200)
            cut = cut if cut > 60 else 200
            parts.append(sentence[:cut])
            sentence = sentence[cut:].strip()
        if sentence:
            parts.append(sentence)
    return parts


def speak(text, playback=None):
    from concurrent.futures import ThreadPoolExecutor

    p = playback or Playback()
    lines = chunks(text)
    if not lines:
        return
    speed = p.speed
    with ThreadPoolExecutor(max_workers=1) as pool:
        next_audio = pool.submit(render, lines[0], speed)
        for i in range(len(lines)):
            data = next_audio.result()
            if i + 1 < len(lines):
                next_audio = pool.submit(render, lines[i + 1], speed)
            p.start(data)
            try:
                winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
            finally:
                p.current = None
