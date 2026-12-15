import json
import re
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from storage import DATA

FILE = DATA / "hearing.json"
LINES = (
    "time to wake up",
    "open LocalSend",
    "resume music on Spotify",
    "what's my battery level",
    "open Calculator",
    "is Chrome installed",
    "open Spotify",
    "what time is it",
    "open Google Chrome",
    "play the current song on Spotify",
)
MODES = ("standard", "clear", "filtered")


def label(device):
    return re.sub(r"^\d+\s*\u00b7\s*", "", device).strip().casefold()


def profiles():
    try:
        data = json.loads(FILE.read_text("utf8"))
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def profile(device):
    data = profiles().get(label(device), {})
    return data if isinstance(data, dict) else {}


def save(device, settings):
    data = profiles()
    if settings:
        data[label(device)] = settings
    else:
        data.pop(label(device), None)
    temp = FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf8")
    temp.replace(FILE)


def words(text):
    from mic_input import strip_wake

    text = strip_wake(text).casefold().replace("local send", "localsend")
    return re.findall("[a-z]+", text.replace("what is", "what's").replace("'", ""))


def errors(expected, actual):
    a, b = words(expected), words(actual)
    row = list(range(len(b) + 1))
    for i, word in enumerate(a, 1):
        old, row = row, [i]
        for j, other in enumerate(b, 1):
            row.append(min(old[j] + 1, row[-1] + 1, old[j - 1] + (word != other)))
    return row[-1]


def levels(pcm):
    x = np.frombuffer(pcm, np.int16).astype(float).reshape(-1, 1600)
    return 10 * np.log10(np.mean(x * x, axis=1) + 0.1) - 90.31


def thresholds(clips):
    floors, voices, pauses = [], [], []
    for pcm in clips:
        db = levels(pcm)
        floor, voice = np.percentile(db, [15, 90])
        active = np.flatnonzero(db > max(floor + 6, voice - 18, -70))
        if voice < -64 or voice - floor < 7 or len(active) < 5:
            continue
        floors.append(floor)
        voices.append(voice)
        pauses.append(int(np.diff(active).max()))
    if len(voices) < 5:
        raise ValueError("Too little clear speech. Check your mic and try again.")
    gate = min(np.median(floors) + 9, np.median(voices) - 17)
    return {
        "gate": int(np.clip(gate, -69, -44)),
        "pause": int(np.clip(max(pauses) + 5, 12, 21)),
        "speech_db": round(float(np.median(voices))),
        "noise_db": round(float(np.median(floors))),
    }


class Replay:
    def __init__(self, pcm):
        self.pcm = pcm
        self.end = threading.Event()

    def read(self, n):
        block, self.pcm = self.pcm[: 2 * n], self.pcm[2 * n :]
        if not self.pcm:
            self.end.set()
        return block, False


def measure(clips, progress, cancel):
    from mic_input import wait_for_wake
    from voice_input import recognize

    result = thresholds(clips[:8])
    scores = {mode: [] for mode in MODES}
    hits = 0
    with TemporaryDirectory() as folder:
        for i, (line, pcm) in enumerate(zip(LINES, clips)):
            replay = Replay(pcm)
            hits += int(bool(wait_for_wake(replay, replay.end, lambda _: None, lambda: None)))
            baseline = None
            for mode in MODES:
                if cancel.is_set():
                    return
                progress(f"Checking phrase {i + 1} of 10   ·   {mode}")
                text = recognize(Path(folder) / "sample.wav", pcm, mode, baseline)
                if mode == "standard":
                    baseline = text
                scores[mode].append(errors(line, text))

    def rank(mode):
        train = scores[mode][:8]
        return sum(train), -train.count(0)

    best = min(MODES, key=rank)
    if sum(scores[best][:8]) > sum(len(words(s)) for s in LINES[:8]) * 0.55:
        raise ValueError("Too many mismatches. Check the input, then read each line once.")
    for key, mode in (("before", "standard"), ("after", best)):
        result[key] = scores[mode][:8].count(0)
        result[key + "_check"] = scores[mode][8:].count(0)
        result[key + "_errors"] = sum(scores[mode][:8])
    return dict(result, mode=best, wake_hits=hits)


CHECK = (
    "open LocalSend",
    "what's my battery level",
    "open Calculator",
    "resume music on Spotify",
    "is Chrome installed",
)


def check(clips, settings, progress, cancel):
    from mic_input import record_command, verified_address, wait_for_wake
    from voice_input import recognize

    base = detected = correct = 0
    with TemporaryDirectory() as folder:
        for i, (line, pcm) in enumerate(zip(CHECK, clips)):
            if cancel.is_set():
                return
            progress(f"Testing command {i + 1} of {len(CHECK)}")
            for index, options in enumerate(({}, settings)):
                stream = Replay(pcm + bytes(64000))
                hit = wait_for_wake(stream, stream.end, lambda _: None, lambda: None, options)
                if index == 0 and hit and hit[1] is False:
                    base += 1
            if not hit or hit[1] is True:
                continue
            prefix, reason = hit
            audio, peak = record_command(
                stream, stream.end, lambda _: None, prefix, cancel, reason, settings
            )
            if not audio or peak < -70:
                continue
            text = recognize(Path(folder) / "test.wav", audio, settings.get("mode", "standard"))
            if not verified_address(text):
                continue
            detected += 1
            correct += int(errors(line, text) == 0)
    return dict(settings, check_base=base, check_wake=detected, check_exact=correct)
