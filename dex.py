import logging
import queue
import random
import re
import sqlite3
import sys
import threading
import tkinter as tk
import winsound
from concurrent.futures import ThreadPoolExecutor
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import filedialog, simpledialog

import hearing
from calibration import open_panel
from console_ui import build
from desktop import APP_QUIPS, HELP, respond
from dex_tray import DexTray, claim_session
from local_chat import LocalChat
from mic_input import (
    addressed_request,
    endpoint_snapshot,
    microphone,
    microphones,
    preferred_input,
    record_command,
    wait_for_wake,
)
from pc_status import canonical_app
from personal import due_reminders, entries, save
from storage import DATA
from voice_hotkey import VoiceHotkey
from voice_input import decode_audio
from voice_output import PREVIEW, Playback, speak, warm

logger = logging.getLogger("dex.listener")

GREETINGS = (
    "Already awake, genius. What's the plan?",
    "I've been listening, bro. You're the one who's late.",
    "I'm awake. Took you long enough.",
)
QUICK_LINES = GREETINGS + tuple(line for group in APP_QUIPS.values() for line in group)


def wake_greeting(text):
    phrase = re.sub(r"[^a-z]+", " ", text.casefold()).strip()
    return bool(re.fullmatch(r"time (?:to |ta |two |for you to )?wake ?up", phrase))


class Assistant:
    def __init__(self, root, show_event=None):
        self.root = root
        self.chat = LocalChat()
        self.events = queue.Queue()
        self.busy = False
        self.recording = False
        self.stop_mic = threading.Event()
        self.closing = threading.Event()
        self.mic_lock = threading.Lock()
        self.wake_session = None
        self.awake = False
        self.startup_chime = root.state() == "withdrawn"
        self.retry_wake = None
        self.audio_endpoints = None
        self.refresh_pending = False
        preferences = entries("setting")
        self.wake_enabled = tk.BooleanVar(value=preferences.get("wake", "on") == "on")
        self.spoken = tk.BooleanVar(value=True)
        try:
            self.audio_endpoints = endpoint_snapshot()
        except Exception:
            logger.exception("Cannot query initial audio endpoints")
        try:
            self.devices, selected = microphones(refresh=True)
        except Exception:
            self.devices, selected = {}, ""
        self.preferred_mic = preferences.get("microphone", "")
        selected = preferred_input(self.devices, selected, self.preferred_mic)
        self.device = tk.StringVar(value=selected)
        self.playback = Playback()
        speed = preferences.get("voice_speed", "1.22")
        self.playback.speed = (
            float(speed) if speed in ("1.0", "1.12", "1.22", "1.32", "1.42") else 1.22
        )
        self.decoder = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dex-decode")
        build(self)
        self.input.focus_set()
        self.tray = (
            DexTray(self.events, show_event, self.wake_enabled.get())
            if show_event is not None
            else None
        )
        root.protocol("WM_DELETE_WINDOW", self.hide)
        self.hotkey = VoiceHotkey(self.events)
        root.after(1000, self.check_reminders)
        threading.Thread(
            target=warm, args=(self.playback, QUICK_LINES, self.closing), daemon=True
        ).start()
        threading.Thread(target=self.chat.warm, args=(HELP,), daemon=True).start()
        root.after(35, self.poll)
        root.after(2500, self.watch_devices)
        self.start_wake()

    def change_speed(self, speed):
        self.playback.speed = float(speed)
        save("setting", "voice_speed", speed)
        self.preview_voice()

    def preview_voice(self):
        if not self.busy:
            self.run(lambda: speak(PREVIEW, self.playback), "Previewing voice…")

    def hide(self):
        if self.tray and self.tray.icon.visible:
            self.root.withdraw()
        else:
            self.root.iconify()

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.input.focus_force()

    def watch_devices(self):
        try:
            snapshot = endpoint_snapshot()
            if snapshot != self.audio_endpoints:
                self.audio_endpoints = snapshot
                self.refresh_pending = True
            if self.refresh_pending and not self.busy and self.wake_enabled.get():
                self.refresh_pending = False
                self.retry_microphone()
        except Exception:
            logger.exception("Audio endpoint check failed")
        finally:
            self.root.after(5000, self.watch_devices)

    def retry_microphone(self):
        if self.retry_wake is not None:
            self.root.after_cancel(self.retry_wake)
        self.retry_wake = None
        if self.busy or not self.wake_enabled.get():
            return
        self.stop_wake()
        if self.mic_lock.locked():
            self.retry_wake = self.root.after(150, self.retry_microphone)
            return
        try:
            with self.mic_lock:
                self.devices, default = microphones(refresh=True)
            self.picker.configure(values=list(self.devices))
            self.device.set(preferred_input(self.devices, default, self.preferred_mic))
        except Exception:
            logger.exception("Microphone refresh failed")
            self.devices = {}
        self.start_wake()

    def select_microphone(self, _event):
        self.preferred_mic = self.device.get()
        save("setting", "microphone", self.preferred_mic)
        self.start_wake()

    def change_wake(self):
        save("setting", "wake", "on" if self.wake_enabled.get() else "off")
        self.start_wake()

    def stop_wake(self):
        if self.wake_session:
            self.wake_session.set()
            self.wake_session = None

    def start_wake(self):
        if self.retry_wake is not None:
            self.root.after_cancel(self.retry_wake)
            self.retry_wake = None
        if self.tray:
            self.tray.update(self.wake_enabled.get(), self.awake)
        if self.busy:
            if not self.wake_enabled.get() and self.wake_session:
                self.stop_mic.set()
                self.wake_session.set()
            return
        self.stop_wake()
        self.level.set(0)
        self.level_label.set("Mic idle")
        if not self.wake_enabled.get():
            self.status.set("Hey Dex off · Ready")
            return
        self.hearing = hearing.profile(self.device.get())
        device = self.devices.get(self.device.get())
        if device is None:
            self.status.set("Waiting for microphone…")
            self.retry_wake = self.root.after(3000, self.retry_microphone)
            return
        self.status.set("Starting Hey Dex…")
        session = threading.Event()
        self.wake_session = session
        self.stop_mic.clear()

        def post(kind, value=None):
            self.events.put(("wake", (session, kind, value)))

        def monitor():
            try:
                with self.mic_lock:
                    if session.is_set():
                        return
                    with microphone(device) as stream:
                        update = lambda db: post("level", db)
                        hit = wait_for_wake(
                            stream, session, update, lambda: post("ready"), self.hearing
                        )
                        if session.is_set() or not hit:
                            return
                        prefix, greeting_only = hit
                        post("activated")
                        audio = record_command(
                            stream,
                            self.stop_mic,
                            update,
                            prefix,
                            session,
                            greeting_only,
                            self.hearing,
                            self.decoder,
                        )
                post("audio", (audio, greeting_only))
            except Exception as exc:
                logger.exception("Listener failed")
                post("failed", str(exc))

        threading.Thread(target=monitor, daemon=True).start()

    def handle_wake(self, session, kind, value):
        if session is not self.wake_session:
            return
        if kind == "level":
            self.show_level(value)
        elif kind == "ready":
            if self.startup_chime:
                self.startup_chime = False
                try:
                    winsound.MessageBeep()
                except RuntimeError:
                    logger.warning("Windows ready sound unavailable")
            logger.info(
                "Listener ready; tray=%s; calibrated=%s", self.root.state(), bool(self.hearing)
            )
            self.status.set("Listening for “Hey Dex”")
            if self.tray:
                self.tray.icon.title = "Dex · Listening for Hey Dex"
        elif kind == "activated":
            self.busy = self.recording = True
            self.picker.configure(state="disabled")
            self.mic_button.configure(text="Finish listening")
            self.status.set("Hey Dex heard · Listening for your command…")
        elif kind in {"audio", "failed"}:
            self.wake_session = None
            self.busy = self.recording = False
            if kind == "failed" or session.is_set():
                self.picker.configure(state="readonly")
                self.mic_button.configure(text="Start listening")
                if kind == "failed":
                    self.status.set(f"Hey Dex will retry in 3 seconds. {value}")
                    if self.tray:
                        self.tray.icon.title = "Dex · Reconnecting microphone"
                    self.retry_wake = self.root.after(3000, self.retry_microphone)
                else:
                    self.start_wake()
                return
            spoken = self.spoken.get()
            audio, greeting_only = value
            self.run(
                lambda: self.process_audio(
                    *audio[:2],
                    spoken,
                    hands_free=True,
                    greeting_only=greeting_only,
                    pending=audio[2],
                ),
                "Recognizing speech…",
            )

    def show_level(self, value):
        self.level.set(max(0, min(60, value + 60)))
        strength = "Quiet" if value < -45 else "Loud" if value > -10 else "Signal"
        self.level_label.set(f"{strength}  {value:.0f} dBFS")

    def add_app(self):
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Choose an application",
            filetypes=[("Windows application", "*.exe")],
        )
        if not path:
            return
        name = simpledialog.askstring(
            "Add app",
            "What should Dex call this app?",
            initialvalue=Path(path).stem,
            parent=self.root,
        )
        if name and name.strip():
            alias = canonical_app(name.strip().casefold())
            save("shortcut", alias, str(Path(path).resolve()))
            self.append("Dex", f"Saved. Say ‘Open {alias}’.")

    def check_reminders(self):
        try:
            if not self.busy:
                messages = due_reminders()
                if messages:
                    self.append("Reminder", "\n".join(messages))
                    if self.spoken.get():
                        self.run(
                            lambda: speak("Reminder. " + ". ".join(messages), self.playback),
                            "Preparing voice…",
                        )
                    else:
                        winsound.MessageBeep()
        except sqlite3.Error as exc:
            self.status.set(f"Reminder storage unavailable: {exc}")
        self.root.after(1000, self.check_reminders)

    def append(self, who, text):
        if who in ("System", "Reminder") or (who == "Dex" and not self.spoken.get()):
            self.toggle("Chat", True)
        self.log.configure(state="normal")
        self.log.insert("end", who + "\n", "who")
        self.log.insert("end", text + "\n\n")
        self.log.configure(state="disabled")
        self.log.see("end")

    def run(self, work, status):
        self.stop_wake()
        self.busy = True
        self.status.set(status)

        def worker():
            import pythoncom

            try:
                pythoncom.CoInitialize()
                try:
                    work()
                finally:
                    pythoncom.CoUninitialize()
            except Exception as exc:
                logger.error("Job failed: %s", type(exc).__name__)
                self.events.put(("error", str(exc)))
            finally:
                self.events.put(("done", ""))

        threading.Thread(target=worker, daemon=True).start()

    def listen(self):
        if self.recording:
            self.stop_mic.set()
            return
        if self.busy:
            return
        self.hearing = hearing.profile(self.device.get())
        device = self.devices.get(self.device.get())
        if device is None:
            self.status.set(
                "No microphone found. Connect one, check Mic settings, then reopen Dex."
            )
            return
        self.stop_mic.clear()
        self.recording = True
        self.picker.configure(state="disabled")
        self.mic_button.configure(text="Finish listening")
        spoken = self.spoken.get()

        def record():
            with self.mic_lock, microphone(device) as stream:
                self.events.put(("status", "Listening…"))
                audio = record_command(
                    stream,
                    self.stop_mic,
                    lambda db: self.events.put(("level", db)),
                    settings=self.hearing,
                    decoder=self.decoder,
                )
            self.process_audio(*audio[:2], spoken, pending=audio[2])

        self.run(record, "Starting microphone…")

    def process_audio(self, pcm, peak, spoken, hands_free=False, greeting_only=False, pending=None):
        self.events.put(("captured", peak))
        transcript = ""
        if peak >= -70 and pcm:
            if pending is not None:
                transcript = pending.result()
            else:
                transcript = decode_audio(pcm, self.hearing.get("mode", "standard"))
        transcript = addressed_request(transcript)
        if not transcript:
            logger.info("Ignored speech without a complete addressed request")
            if not hands_free:
                self.events.put(("status", "Start with Hey Dex and say your request together."))
            return
        if self.closing.is_set():
            return
        if wake_greeting(transcript):
            logger.info("Wake greeting recognized")
            greeting = random.choice(GREETINGS)
            self.events.put(("awaken", greeting))
            if spoken:
                self.events.put(("status", "Preparing voice…"))
                speak(greeting, self.playback)
            return
        if greeting_only is True:
            return
        self.events.put(("user", "Hey Dex, " + transcript))
        self.answer(transcript, spoken)

    def send(self):
        message = self.input.get().strip()
        if self.busy or not message:
            return
        if len(message) <= 3500:
            self.input.delete(0, "end")
        self.toggle("Chat", True)
        self.submit(message)

    def submit(self, message):
        if len(message) > 3500:
            self.status.set("Shorten the message to 3,500 characters.")
            return
        spoken = self.spoken.get()
        self.append("You", message)
        self.run(lambda: self.answer(message, spoken), "Working…")

    def answer(self, message, spoken):
        self.events.put(("status", "Working…"))
        announcements = []

        def announce(line):
            self.events.put(("reply", line))
            if spoken:
                announcements.append(voices.submit(speak, line, self.playback))

        with ThreadPoolExecutor(max_workers=1) as voices:
            answer = respond(message, self.chat, announce=announce)
            self.events.put(("reply", answer))
        announced = any(job.exception() is None for job in announcements)
        if spoken and not (
            announced and answer.startswith(("Asked Windows to open ", "Launching "))
        ):
            self.events.put(("status", "Preparing voice…"))
            if len(answer) >= 1600:
                speak("The full result is in the chat.", self.playback)
            else:
                speak(answer, self.playback)

    def poll(self):
        if self.tray and self.tray.restore_requested():
            self.show()
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "quit":
                self.close()
                return
            if kind == "show":
                self.show()
            elif kind == "tray_error":
                self.show()
                self.append("System", f"Tray unavailable: {value}")
            elif kind == "toggle_wake":
                self.wake_enabled.set(not self.wake_enabled.get())
                self.change_wake()
            elif kind == "awaken":
                self.awake = True
                self.append("You", "Hey Dex, time to wake up.")
                self.append("Dex", value)
            elif kind == "wake":
                self.handle_wake(*value)
            elif kind == "listen":
                self.listen()
            elif kind == "hotkey":
                self.shortcut.set(value)
            elif kind in {"reply", "error"}:
                self.append("Dex" if kind == "reply" else "System", value)
                if kind == "error":
                    self.status.set("See the error in chat.")
            elif kind == "level":
                self.show_level(value)
            elif kind == "captured":
                self.recording = False
                self.mic_button.configure(state="disabled", text="Transcribing…")
                self.level.set(0)
                self.level_label.set(f"Peak {value:.0f} dBFS" if value > -100 else "No signal")
                self.status.set("Recognizing speech…")
            elif kind == "user":
                self.append("You", value)
            elif kind.startswith("status"):
                self.status.set(value)
            elif kind == "done":
                self.busy = False
                self.recording = False
                self.mic_button.configure(state="normal", text="Start listening")
                self.picker.configure(state="readonly")
                self.start_wake()
        self.root.after(35, self.poll)

    def close(self):
        self.closing.set()
        if self.tray:
            self.tray.stop()
        self.stop_wake()
        self.stop_mic.set()
        self.hotkey.close()
        self.decoder.shutdown(wait=False, cancel_futures=True)
        self.chat.close()
        self.root.destroy()


def main():
    if "--self-test" in sys.argv:
        from diagnostics import check

        raise SystemExit(check())
    hidden = "--tray" in sys.argv
    show_event = claim_session(hidden)
    if show_event is None:
        return
    handler = RotatingFileHandler(
        DATA / "listener.log", maxBytes=250000, backupCount=1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(handler)
    logger.info("Dex started, tray=%s", hidden)
    root = tk.Tk()
    if hidden:
        root.withdraw()
    app = Assistant(root, show_event)
    if "--calibrate" in sys.argv:
        root.after(450, lambda: open_panel(app))
    root.mainloop()


if __name__ == "__main__":
    main()
