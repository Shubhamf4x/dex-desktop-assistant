<img src="docs/orb.png" width="200" align="right" alt="Dex's amber voice visualizer during speech">

# Dex · Local AI Assistant for Windows

Speak a command, type a question, or save a routine. Dex runs English speech recognition, chat, and voice synthesis on your PC. Once setup finishes, the core assistant works offline without a cloud account or API key.

**“Hey Dex, open Calculator then minimize it.”**

Dex routes supported commands directly to Windows. Questions go to a local language model. Generated replies never enter the command dispatcher.

<br clear="right">

## Install Dex for Windows

[**Download Dex Setup for Windows x64**](https://github.com/Shubhamf4x/dex-desktop-assistant/releases/download/v1.0.0/Dex-Setup-1.0.0-x64.exe) · [Release notes and checksum](https://github.com/Shubhamf4x/dex-desktop-assistant/releases/latest)

1. Run the installer on Windows 10 or 11 x64. Allow 6 GB of free disk space and keep your internet connection active during setup.
2. Setup includes Python and downloads about 2.5 GB of additional files from Hugging Face and PyPI. It verifies each download with SHA-256. You do not need a developer account, an API key or a separate Python installation.
3. Launch **Dex** from Start. Type `help` or allow microphone access and say **“Hey Dex, open Calculator.”**

The installer is unsigned. Windows may show an unknown publisher warning. Verify the file against the SHA-256 checksum on the release page. To uninstall, exit Dex from the tray and use **Settings → Apps**. Your personal profile remains on this PC.

## Run from source

Use Windows 10 or 11 x64, Python 3.12 x64 with Tk, and several gigabytes of free disk space. Setup needs internet access to download Python packages, models, and Windows runtimes. A microphone is optional for typed chat.

From PowerShell in the repository folder, run

```powershell
.\start_dex.bat
```

On first launch, the script creates a virtual environment, installs dependencies, and checks downloaded model and runtime files against SHA-256 hashes. Keep the terminal open until the Dex window appears. If setup stops, run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1` from the project folder to retry.

- **Type** in the message box and press **Enter**. Type `help` for the full command list.
- **Speak** when the listener is ready. Begin every spoken request with **Hey Dex**, even when using the microphone button or **Ctrl+Alt+J**. Say the wake phrase and request together.
- **Close** the window to keep Dex in the system tray. Right-click the tray icon to toggle hands-free listening or choose **Exit Dex**. Dex starts manually.

## What to try

Use these examples as typed commands. For voice, add “Hey Dex” at the beginning.

| Task | Example |
| --- | --- |
| Check an installation | Is Chrome installed? |
| Launch an app | Open LocalSend |
| Control playback | Resume Spotify |
| Adjust Windows audio | Set volume to 30% |
| Inspect a window | Inspect Calculator |
| Find a file | Find invoice in Downloads |
| Read visible text | Explain my screen |
| Set a reminder | Remind me in 15 minutes to stretch |
| Save a routine | Save routine work as open Notepad then open Calculator |
| Replay a routine | Run routine work |
| Check a calculation | Is 7 × 8 = 54? |

Spotify control needs an active desktop media session. Window controls depend on what each app exposes through Windows UI Automation. For apps outside the Start menu, use **Settings → Add app** to register an executable under a spoken name.

## Tune voice and recognition

Select your microphone in **Settings** and check the input meter while speaking. The animated orb reacts to your microphone and to Michael, the offline US English voice. Use **Preview voice** to compare speaking speeds from 1.0× to 1.42×.

Under **Settings → Calibrate**, use **Train Hey Dex** to record three wake samples. **Calibrate (10)** compares recognition settings using eight phrases and checks the result on two more. **Quick test (5)** measures recognition without running commands. Use **Reset profile** to remove the saved pattern for that microphone.

If the meter stays flat, check Windows microphone permissions for desktop apps. If the first chat reply takes longer, the local model may still be loading. Dex tries Vulkan acceleration and falls back to CPU.

## Privacy and limits

- Hands-free mode keeps a short audio buffer in memory. Dex uses temporary files during transcription and discards calibration recordings after scoring. Wake matching helps recognition. It cannot identify a speaker or prevent every false activation.
- Settings, optional numerical wake patterns, reminders, shortcuts, saved facts, routines, and diagnostic logs live under `%LOCALAPPDATA%\DexAssistant`. Keep this directory private.
- Screen and clipboard commands process text locally on request. Web searches and website launches use your default browser and send requests to the relevant sites. Chat has no live web retrieval.
- The repository contains source code and project assets. Model weights, virtual environments, local data, and packaged executables are excluded.

## Development

| Component | Implementation |
| --- | --- |
| Command routing and Windows actions | `desktop.py`, `pc_status.py`, `system_controls.py` |
| Wake detection and calibration | sherpa-onnx, Vosk, WebRTC VAD |
| English transcription | whisper.cpp, Whisper small.en, Silero VAD, GTCRN |
| Chat | Qwen3-4B-Instruct-2507 through llama.cpp on loopback |
| Speech | Kokoro ONNX with Michael |
| Interface | Tk, ModernGL, Pillow fallback, pystray |

After setup, run the unit tests and the local integration check.

```powershell
.\.venv\Scripts\python.exe -m unittest discover
.\.venv\Scripts\python.exe dex.py --self-test
```

The integration check synthesizes a sample command, tests recognition without executing it, and writes results to `%LOCALAPPDATA%\DexAssistant\diagnostics.txt`. It checks OpenGL even on systems that use the fallback renderer.

### Build the Windows app

Exit Dex before rebuilding. The build replaces `dist\Dex`.

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe build_dex.py
.\.venv\Scripts\python.exe audit_release.py
Start-Process .\dist\Dex\Dex.exe -ArgumentList '--self-test' -Wait
```

Keep `Dex.exe` beside its `_internal` directory. The executable depends on the bundled runtime and models.

### Build the online installer

Use Inno Setup 6.7.3 and Visual Studio 2022 with the x64 C++ redistributable files installed. Start from the prepared Python environment with PyInstaller installed. The installer build uses a separate staging directory and leaves the portable build untouched.

- Run `.\.venv\Scripts\python.exe build_dex.py --installer`.
- Run `.\.venv\Scripts\python.exe audit_release.py --installer` and check for zero findings.
- Compile `Dex.iss` with Inno Setup. The result is written to `build\release`.

## License and credits

Dex uses the [MIT license](LICENSE) and retains the website catalog from [SIVA’s original project](https://github.com/peddapudisiva/JARVIS-AI-ASSISTANT/tree/1166475). Third-party libraries, runtimes, and model weights have separate licenses. Review their terms before redistributing a packaged build.
