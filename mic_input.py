import json
import logging
import math
import queue
import re
import wave
from array import array
from collections import deque
from functools import lru_cache
from pathlib import Path

import sounddevice as sd
import webrtcvad

logger = logging.getLogger("dex.listener")
RATE = 16000
FRAMES = RATE // 10


def microphones(refresh=False):
    if refresh:
        sd._terminate()
        sd._initialize()
    api = next(host for host in sd.query_hostapis() if host["name"] == "MME")
    devices = sd.query_devices()
    inputs = {
        f"{i} · {devices[i]['name']}": i
        for i in api["devices"]
        if devices[i]["max_input_channels"] and "Sound Mapper" not in devices[i]["name"]
    }
    default = next(
        (name for name, i in inputs.items() if i == api["default_input_device"]),
        next(iter(inputs), ""),
    )
    return inputs, default


def preferred_input(inputs, default, preferred):
    if preferred in inputs:
        return preferred

    label = preferred.partition(" · ")[-1].casefold().strip()
    matches = [key for key in inputs if key.partition(" · ")[-1].casefold().strip() == label]
    return matches[0] if len(matches) == 1 else default


def endpoint_snapshot():
    from pycaw.pycaw import AudioUtilities

    inputs = AudioUtilities.GetAllDevices(data_flow=1, device_state=1)
    default = AudioUtilities.GetMicrophone()
    return (default.GetId() if default else None, tuple(sorted(device.id for device in inputs)))


class Microphone:
    def __init__(self, device):
        self.blocks = queue.Queue(maxsize=20)
        self.stream = sd.RawInputStream(
            device=device,
            channels=1,
            samplerate=RATE,
            dtype="int16",
            blocksize=FRAMES,
            callback=self.receive,
        )

    def receive(self, data, _frames, _timing, status):
        if self.blocks.full():
            try:
                self.blocks.get_nowait()
            except queue.Empty:
                pass
            status = True
        self.blocks.put_nowait((bytes(data), bool(status)))

    def __enter__(self):
        self.stream.__enter__()
        return self

    def __exit__(self, *args):
        self.stream.__exit__(*args)

    def read(self, _frames):
        try:
            return self.blocks.get(timeout=3)
        except queue.Empty as exc:
            raise TimeoutError("Microphone stopped delivering audio.") from exc


def microphone(device):
    return Microphone(device)


def level(pcm):
    samples = array("h", pcm)
    rms = math.sqrt(sum(n * n for n in samples) / len(samples))
    return 20 * math.log10(max(0.33, rms) / 32768)


@lru_cache(maxsize=1)
def spotter():
    from sherpa_onnx import KeywordSpotter

    root = Path(__file__).resolve().parent
    model = root / "models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
    files = {
        part: str(model / f"{part}-epoch-12-avg-2-chunk-16-left-64.int8.onnx")
        for part in ("encoder", "decoder", "joiner")
    }
    return KeywordSpotter(
        **files,
        tokens=str(model / "tokens.txt"),
        keywords_file=str(root / "wake_words.txt"),
        num_threads=1,
        keywords_score=2.4,
        keywords_threshold=0.09,
        max_active_paths=8,
        num_trailing_blanks=0,
    )


@lru_cache(maxsize=1)
def wake_model():
    import vosk

    vosk.SetLogLevel(-1)
    return vosk.Model(str(Path(__file__).resolve().parent / "models/vosk-model-small-en-us-0.15"))


def secondary_detector():
    from vosk import KaldiRecognizer

    phrases = [
        "hey dex",
        "hey decks",
        "hey deck",
        "hey text",
        "hey guys",
        "hey alex",
        "hey",
        "time to wake up",
        "[unk]",
    ]
    return KaldiRecognizer(wake_model(), RATE, json.dumps(phrases))


def wait_for_wake(stream, cancelled, update, ready, settings=None):
    settings = settings or {}
    extra = settings.get("wake_hits", 10) < 8
    from wake_pattern import Matcher

    matcher = Matcher(settings) if settings.get("patterns") else None
    candidate = 0
    signal = settings.get("speech_db", -35) - 18
    import numpy as np

    detector = spotter()
    state = detector.create_stream()
    backup = secondary_detector()
    recent = deque(maxlen=35)
    started = False
    while not cancelled.is_set():
        block, overflow = stream.read(FRAMES)
        pcm = bytes(block)
        if not started:
            ready()
            started = True
        if overflow:
            state = detector.create_stream()
            backup.Reset()
            recent.clear()
            if matcher:
                matcher = Matcher(settings)
            candidate = 0
        recent.append(pcm)
        db = level(pcm)
        update(db)
        state.accept_waveform(RATE, np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768)
        while detector.is_ready(state):
            detector.decode_stream(state)
            if detector.get_result(state):
                logger.info("Primary wake detector matched")
                return b"".join(list(recent)[-18:]), False
        if backup.AcceptWaveform(pcm):
            phrase = json.loads(backup.Result())["text"]
        else:
            phrase = json.loads(backup.PartialResult())["partial"]
        if re.search(r"\bhey (?:dex|decks|deck|text)\b", phrase):
            logger.info("Secondary wake detector matched")
            return b"".join(list(recent)[-18:]), False
        if re.search(r"\b(?:time )?to wake up\b", phrase):
            logger.info("Secondary greeting candidate")
            return b"".join(recent), True
        matched = matcher is not None and matcher.match(pcm)
        if extra or matcher:
            if re.search(r"\bhey (alex|guys)\b", phrase):
                candidate = 0
            elif candidate:
                candidate -= 1
                if not candidate:
                    return b"".join(list(recent)[-22:]), "verify"
            elif matched:
                candidate = 4
            elif extra and db >= signal and re.search(r"\b(hey|dex|decks|deck)\b", phrase):
                candidate = 5
    return None


ADDRESS = re.compile(r"^\s*hey[\s,.-]+dex(?=$|[\s,.!?:;—-])[\s,.!?:;—-]*", re.IGNORECASE)


def verified_address(text):
    return bool(ADDRESS.match(text))


def addressed_request(text):
    match = ADDRESS.match(text)
    return text[match.end() :].strip() if match else ""


def strip_wake(text):
    return addressed_request(text) or text


def record_command(
    stream,
    stop,
    update,
    prefix=b"",
    cancelled=None,
    greeting_only=False,
    settings=None,
    decoder=None,
):
    wait_limit = 90
    pending = None
    attempted = False
    settings = settings or {}
    gate = settings.get("gate", -65)
    pause = settings.get("pause", 12)
    detector = webrtcvad.Vad(2)
    slice_bytes = (RATE // 50) * 2
    peak = level(prefix) if prefix else -100
    blocks = []
    last_voice = 0
    for tick in range(1, 301):
        if stop.is_set() or (cancelled is not None and cancelled.is_set()):
            break
        block, _ = stream.read(FRAMES)
        pcm = bytes(block)
        blocks.append(pcm)
        db = level(pcm)
        peak = max(peak, db)
        update(db)
        voiced = sum(
            detector.is_speech(pcm[pos : pos + slice_bytes], RATE)
            for pos in range(0, len(pcm), slice_bytes)
        )
        if voiced >= 2 and db > gate:
            last_voice = tick
            if pending is not None:
                pending.cancel()
                pending = None
        if greeting_only is True and tick >= 5:
            break

        if prefix and not last_voice and tick >= pause:
            break

        if decoder and not attempted and last_voice and tick - last_voice == 3 and tick > 6:
            from voice_input import decode_audio

            attempted = True
            pending = decoder.submit(
                decode_audio, prefix + b"".join(blocks), settings.get("mode", "standard")
            )
        if (last_voice and tick - last_voice >= pause) or (not last_voice and tick >= wait_limit):
            break
    result = prefix + b"".join(blocks), peak
    return (*result, pending) if decoder else result


def write_audio(path, pcm):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        wav.writeframes(pcm)
