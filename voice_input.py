import json
import logging
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

from mic_input import RATE, write_audio

logger = logging.getLogger("dex.listener")
MODELS = Path(__file__).resolve().parent / "models"


def normalize(pcm):
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if not samples.size:
        return pcm
    samples -= samples.mean()
    peak = float(np.max(np.abs(samples)))
    if peak < 40:
        return pcm

    gain = min(8.0, max(1.0, 24576 / peak))
    return np.clip(samples * gain, -32768, 32767).astype(np.int16).tobytes()


def filtered_audio(pcm):
    import sherpa_onnx

    config = sherpa_onnx.OnlineSpeechDenoiserConfig()
    config.model.gtcrn.model = str(MODELS / "gtcrn_simple.onnx")
    denoiser = sherpa_onnx.OnlineSpeechDenoiser(config)
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
    cleaned = denoiser.run(samples, RATE).samples
    audio = np.asarray(cleaned, dtype=np.float32)
    return normalize(np.clip(audio * 32768, -32768, 32767).astype(np.int16).tobytes())


def recognize(path, pcm, mode="standard", fallback=None):
    if mode in ("clear", "filtered"):
        audio = filtered_audio(pcm) if mode == "filtered" else normalize(pcm)
        write_audio(path, audio)
        text, confidence = decode(path, beam=4, clear=True)
        if confidence >= 0.5 and text:
            return text
        if fallback is not None:
            return fallback
    write_audio(path, normalize(pcm))
    text, confidence = decode(path)
    if confidence < 0.68 and (MODELS / "gtcrn_simple.onnx").is_file():
        retry = path.with_suffix(".filtered.wav")
        try:
            write_audio(retry, filtered_audio(pcm))
        except (RuntimeError, ValueError, OSError, ImportError):
            logger.warning("Noise filter unavailable")
            return text if confidence >= 0.5 else ""
        alternative, score = decode(retry, beam=5)
        logger.info("Recognition retry: original %.2f, filtered %.2f", confidence, score)
        if score > confidence:
            text, confidence = alternative, score
    return text if confidence >= 0.5 else ""


def decode(path, beam=2, clear=False):
    engine = MODELS / "whisper/Release/whisper-cli.exe"
    model = MODELS / "ggml-small.en-q5_1.bin"
    vad = MODELS / "ggml-silero-v6.2.0.bin"
    if not all(p.is_file() for p in (engine, model, vad)):
        raise RuntimeError(
            "Voice recognition needs its local models. Run setup.ps1 to install them."
        )
    output = path.with_suffix(".result")

    with wave.open(str(path), "rb") as audio:
        seconds = audio.getnframes() / audio.getframerate()
    context = min(1500, max(320, int(seconds * 50) + 110))
    prompt = "Vocabulary: Hey Dex, LocalSend, Calculator, Chrome, Spotify, paused music, resume playback, Notepad, Explorer, GitHub."
    if clear:
        context = max(600, context)
        prompt = "Vocabulary: Hey Dex, LocalSend, Calculator, Google Chrome, Spotify and Notepad."
    result = subprocess.run(
        [
            str(engine),
            "-m",
            str(model),
            "-f",
            str(path),
            "-l",
            "en",
            "-t",
            "6",
            "-ac",
            str(context),
            "-bs",
            str(beam),
            "-bo",
            str(beam),
            "--prompt",
            prompt,
            "--vad",
            "-vm",
            str(vad),
            "-vspd",
            "100",
            "-vp",
            "350",
            "-vsd",
            "850" if clear else "450",
            "-nf",
            "-sns",
            "-ojf",
            "-of",
            str(output),
        ],
        capture_output=True,
        timeout=120,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError(
            "Whisper could not decode this recording. Check the installed voice models."
        )
    segments = json.loads(Path(str(output) + ".json").read_text(encoding="utf-8"))["transcription"]
    words = []
    confidence = 1.0
    for segment in segments:
        tokens = [
            t["p"]
            for t in segment["tokens"]
            if not t["text"].strip().startswith("[") and any(c.isalnum() for c in t["text"])
        ]
        if not tokens:
            continue
        confidence = min(confidence, sum(tokens) / len(tokens))
        words.append(segment["text"].strip())
    return " ".join(words).strip(), confidence if words else 0.0


def decode_audio(pcm, mode="standard"):
    with tempfile.TemporaryDirectory() as temp:
        return recognize(Path(temp) / "utterance.wav", pcm, mode)
