import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
args = [
    sys.executable,
    "-m",
    "PyInstaller",
    "--onedir",
    "--windowed",
    "--noconfirm",
    "--noupx",
    "--name",
    "Dex",
    "--icon",
    "Dex.ico",
    "--add-data",
    "wake_words.txt;.",
    "--copy-metadata",
    "kokoro-onnx",
    "--copy-metadata",
    "phonemizer",
    "--hidden-import",
    "pystray._win32",
    "--hidden-import",
    "glcontext.wgl",
    "--hidden-import",
    "_cffi_backend",
    "--hidden-import",
    "win32timezone",
    "--hidden-import",
    "comtypes.stream",
    "--hidden-import",
    "comtypes.client",
    "--exclude-module",
    "pytest",
    "--exclude-module",
    "IPython",
    "--exclude-module",
    "torch",
    "--exclude-module",
    "matplotlib",
    "--exclude-module",
    "pandas",
]
for package in ("espeakng_loader", "sherpa_onnx", "vosk", "kokoro_onnx"):
    args += ["--collect-binaries", package, "--collect-data", package]
args.append("dex.py")
subprocess.run(args, check=True)
target = ROOT / "dist" / "Dex"
model = ROOT / "models"
dst = target / "_internal" / "models"


def include(source):
    dest = dst / source.relative_to(model)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)


for name in (
    "chat.gguf",
    "ggml-silero-v6.2.0.bin",
    "ggml-small.en-q5_1.bin",
    "gtcrn_simple.onnx",
    "kokoro-v1.0.int8.onnx",
    "michael.bin",
):
    include(model / name)
for folder in ("runtime", "vulkan", "whisper/Release"):
    path = model / folder
    names = ["ggml-base.dll", "ggml.dll"]
    if folder.startswith("whisper"):
        names += ["whisper-cli.exe", "whisper.dll"]
    else:
        names += [
            "llama-server.exe",
            "llama-server-impl.dll",
            "llama-common.dll",
            "llama.dll",
            "mtmd.dll",
            "libomp.dll",
        ]
    if folder == "vulkan":
        names.append("ggml-vulkan.dll")
    for name in names:
        include(path / name)
    for file in path.glob("ggml-cpu-*.dll"):
        include(file)
kws = model / "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
include(kws / "tokens.txt")
for name in ("decoder", "encoder", "joiner"):
    include(kws / (name + "-epoch-12-avg-2-chunk-16-left-64.int8.onnx"))
for file in (model / "vosk-model-small-en-us-0.15").rglob("*"):
    if file.is_file() and file.suffix in {
        ".mdl",
        ".conf",
        ".int",
        ".fst",
        ".dubm",
        ".ie",
        ".mat",
        ".stats",
    }:
        include(file)
shutil.copyfile(ROOT / "LICENSE", target / "LICENSE.txt")
shutil.copyfile(ROOT / "README.md", target / "README.md")
(target / "docs").mkdir(exist_ok=True)
shutil.copyfile(ROOT / "docs/orb.png", target / "docs/orb.png")
print("Dex build ready")
