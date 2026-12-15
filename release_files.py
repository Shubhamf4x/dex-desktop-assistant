import os
import shutil
import sys
from importlib.metadata import distributions
from pathlib import Path
from urllib.request import urlopen

LICENSES = {
    "llama.cpp": "ggml-org/llama.cpp/b13170/LICENSE",
    "whisper.cpp": "ggml-org/whisper.cpp/b5907/LICENSE",
    "Whisper": "openai/whisper/main/LICENSE",
    "Silero": "snakers4/silero-vad/master/LICENSE",
    "GTCRN": "Xiaobin-Rong/gtcrn/main/LICENSE",
    "Vosk": "alphacep/vosk-api/v0.3.45/COPYING",
    "PortAudio": "PortAudio/portaudio/master/LICENSE.txt",
    "tqdm": "tqdm/tqdm/master/LICENCE",
}

PACKAGES = """
attrs certifi cffi charset-normalizer cloudpickle colorama comtypes dlinfo flatbuffers
glcontext idna joblib kokoro-onnx moderngl numpy onnxruntime packaging pillow protobuf
psutil pycaw pycparser pyinstaller pystray pywin32 pywinauto requests screen-brightness-control
sentencepiece setuptools sherpa-onnx sherpa-onnx-core six sounddevice srt tqdm
typing-extensions urllib3 vosk webrtcvad-wheels websockets wmi
""".split()


def add_runtime(target):
    root = Path(os.environ["ProgramFiles"]) / "Microsoft Visual Studio/2022"
    dirs = sorted(root.glob("*/VC/Redist/MSVC/14.*/x64/Microsoft.VC143.OpenMP"))
    if not dirs:
        raise RuntimeError("Install Visual Studio 2022 C++ x64 redistributable files.")
    runtime = dirs[-1]
    crt = runtime.parent / "Microsoft.VC143.CRT"
    files = [
        runtime / "vcomp140.dll",
        crt / "msvcp140.dll",
        crt / "vcruntime140.dll",
        crt / "vcruntime140_1.dll",
        crt / "msvcp140_1.dll",
    ]
    for folder in ("runtime", "vulkan", "whisper/Release"):
        for source in files:
            shutil.copyfile(source, target / "_internal/models" / folder / source.name)


def prepare(target):
    add_runtime(target)
    folder = target / "Licenses"
    folder.mkdir(exist_ok=True)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", folder / "Python.txt")
    shutil.copyfile("models/runtime/LICENSE-LLVM-OpenMP", folder / "LLVM-OpenMP.txt")
    for name, path in LICENSES.items():
        with urlopen("https://raw.githubusercontent.com/" + path, timeout=45) as response:
            text = response.read().decode("utf8")
        (folder / (name + ".txt")).write_text(text, encoding="utf8")
    versions = []
    for dist in distributions():
        name = dist.name.lower().replace("_", "-")
        if name not in PACKAGES and not name.startswith("winrt-"):
            continue
        versions.append(f"{dist.name} {dist.version}")
        for i, item in enumerate(dist.files or ()):
            if item.name.lower().startswith(("license", "notice", "copying", "thirdpartynotices")):
                source = Path(dist.locate_file(item))
                if source.is_file():
                    shutil.copyfile(source, folder / f"{name}-{i}.txt")
    notices = """Dex desktop assistant
https://github.com/Shubhamf4x/dex-desktop-assistant

Dex source is available under the MIT license. Third-party components retain
their own terms. See Licenses for component notices. The installer downloads
Qwen3-4B-Instruct-2507 (Apache 2.0, quantized by Unsloth), phonemizer and
espeakng-loader directly from their upstream hosts.

https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF
https://pypi.org/project/phonemizer/3.6.0/
https://pypi.org/project/espeakng-loader/0.2.4/
https://github.com/espeak-ng/espeak-ng
https://github.com/moses-palmer/pystray/tree/v0.19.5
https://github.com/pyinstaller/pyinstaller/tree/v6.22.3

Speech models and engines
Kokoro v1.0 int8 and Michael (single extracted voice), Apache 2.0
https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0
https://huggingface.co/hexgrad/Kokoro-82M
https://huggingface.co/ggerganov/whisper.cpp
https://huggingface.co/ggml-org/whisper-vad
https://github.com/k2-fsa/sherpa-onnx
https://alphacephei.com/vosk/models
https://github.com/Xiaobin-Rong/gtcrn

Microsoft Visual C++ Redistributable for Visual Studio 2022 (x64)
Copyright Microsoft Corporation. All rights reserved.

Build dependencies and libraries
"""
    (target / "ThirdPartyNotices.txt").write_text(
        notices + "\n".join(sorted(versions)), encoding="utf8"
    )
