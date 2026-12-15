import queue
import threading
import tkinter as tk
from tkinter import ttk

import hearing
from mic_input import level, microphone
from wake_pattern import sample


def open_panel(app):
    if app.busy or getattr(app, "calibration_open", False):
        return
    app.calibration_open = True
    top = tk.Toplevel(app.root)
    top.title("Dex   /   English voice calibration")
    top.configure(bg="#101013")
    top.geometry("720x355")
    top.attributes("-topmost", True)
    top.grab_set()
    cancel = threading.Event()
    messages = queue.Queue()
    checking = False
    training = False
    collected = []
    name = app.device.get()
    device = app.devices.get(name)

    def label(text, size, color):
        widget = tk.Label(
            top, text=text, fg=color, bg="#101013", wraplength=680, font=("Segoe UI", size)
        )
        widget.pack(pady=7)
        return widget

    label(name, 11, "#efc17d")
    status = label("Train Hey Dex   /   3 wake samples, about 15 seconds", 13, "white")
    phrase = label("Read each line when you see Listening", 19, "#ffb644")
    meter = ttk.Progressbar(top, length=540, maximum=65)
    meter.pack(pady=7)
    note = label(
        "Train Hey Dex saves a local numerical pattern. Reset profile deletes it. Test commands are disabled and audio is discarded after scoring.",
        11,
        "white",
    )
    bar = ttk.Frame(top)
    bar.pack(pady=10)

    def close():
        cancel.set()
        app.calibration_open = False
        top.destroy()

    def reset():
        collected.clear()
        hearing.save(name, None)
        app.start_wake()
        note.configure(text="Restored standard recognition for this input.")
        reset_btn.configure(state="disabled")

    def worker():
        lines = ("",) * 3 if training else (hearing.CHECK if checking else hearing.LINES)
        clips = []
        try:
            with app.mic_lock, microphone(device) as stream:
                for i, line in enumerate(lines, 1):
                    if training and i <= len(collected):
                        continue
                    title = f"{i} / {len(lines)}"
                    messages.put(("line", "Hey Dex, " + line if line else "Hey Dex"))
                    chunks = []
                    ticks = 80 if line else 47
                    for j in range(ticks):
                        if cancel.is_set():
                            return
                        if j in (0, 10, 20):
                            messages.put(
                                (
                                    "status",
                                    title
                                    + (
                                        "   ·   Listening"
                                        if j == 20
                                        else f"   ·   Get ready in {2 - j // 10}"
                                    ),
                                )
                            )
                        block, overflow = stream.read(1600)
                        if overflow and j >= 18:
                            raise ValueError("Microphone audio dropped out. Please retry.")
                        messages.put(("level", (level(block), (ticks - j) / 10)))
                        if training or j >= 18:
                            chunks.append(bytes(block))
                    pcm = b"".join(chunks)
                    if training:
                        settings = hearing.profile(name)
                        gate = max(-69, min(-55, settings.get("gate", -65)))
                        try:
                            collected.append(sample(pcm, gate))
                        except ValueError as exc:
                            raise ValueError(
                                f"{len(collected)} of 3 kept. {exc} Click Train Hey Dex to resume."
                            ) from exc
                        continue
                    if max(hearing.levels(pcm)) < -64:
                        raise ValueError("No clear voice detected. Check the selected microphone.")
                    clips.append(pcm)
            messages.put(("line", "All done speaking. Comparing settings…"))
            messages.put(("note", "This may take a couple of minutes. No more speech needed."))

            def progress(s):
                messages.put(("status", s))

            if training:
                settings = hearing.profile(name)
                from wake_pattern import build

                try:
                    settings.update(build(collected.copy(), settings))
                finally:
                    collected.clear()
                result = settings
            elif checking:
                result = hearing.check(clips, hearing.profile(name), progress, cancel)
            else:
                result = hearing.measure(clips, progress, cancel)
            if not cancel.is_set():
                messages.put(("result", result))
        except Exception as exc:
            messages.put(("failed", str(exc)))
        finally:
            clips.clear()

    def start(test=False):
        nonlocal checking, training
        checking = bool(test)
        training = test == "voice"
        if app.busy or device is None or app.device.get() != name:
            note.configure(
                text="Wait for Dex to be idle and reopen calibration with a working microphone."
            )
            return
        train_btn.configure(state="disabled")
        check_btn.configure(state="disabled")
        begin.configure(state="disabled")
        reset_btn.configure(state="disabled")
        status.configure(text="Connecting to your microphone…")
        app.run(worker, "Calibrating voice…")

    def poll():
        if cancel.is_set():
            return
        while not messages.empty():
            kind, value = messages.get()
            if kind == "line":
                phrase.configure(text=value)
            elif kind == "status":
                status.configure(text=value)
            elif kind == "note":
                note.configure(text=value)
            elif kind == "level":
                db, left = value
                meter.configure(value=max(0, 65 + db))
                note.configure(text=f"{db:.0f} dBFS    ·    {left:.1f} seconds left")
            elif kind in ("failed", "result"):
                train_btn.configure(state="normal")
                check_btn.configure(state="normal")
                begin.configure(text="Calibrate (10)", state="normal")
                reset_btn.configure(state="normal")
                leave.configure(text="Done")
                if kind == "result":
                    try:
                        if not checking:
                            previous = hearing.profile(name)
                            value.update(
                                {k: v for k, v in previous.items() if k.startswith("pattern")}
                            )
                        hearing.save(name, value)
                    except OSError as exc:
                        status.configure(text="Could not save settings")
                        note.configure(text=str(exc))
                        continue
                    if not app.busy:
                        app.start_wake()
                    if training:
                        status.configure(text="Personal wake pattern saved. Audio discarded.")
                        phrase.configure(text="Your Hey Dex pattern is active")
                        note.configure(
                            text="Quick test (5) checks your commands without running them."
                        )
                        continue
                    if checking:
                        status.configure(
                            text="Personal wake pattern saved. Audio discarded."
                            if training
                            else "Quick test complete. Audio discarded."
                        )
                        phrase.configure(
                            text=f"Wake detection   {value['check_base']}/5 -> {value['check_wake']}/5"
                        )
                        note.configure(
                            text=f"Commands heard exactly with your profile: {value['check_exact']}/5"
                        )
                        continue
                    status.configure(
                        text=f"Saved   ·   {value['mode']}   ·   Wake detected {value['wake_hits']}/10"
                    )
                    phrase.configure(
                        text=f"Exact commands   {value['before']}/8 → {value['after']}/8"
                    )
                    note.configure(
                        text=f"Separate check   {value['before_check']}/2 → {value['after_check']}/2.   Audio discarded. Listening resumes automatically."
                    )
                else:
                    phrase.configure(text="Your previous settings are unchanged")
                    status.configure(text="Calibration stopped")
                    note.configure(text=value)
        top.after(60, poll)

    train_btn = ttk.Button(bar, text="Train Hey Dex", command=lambda: start("voice"))
    train_btn.pack(side="left", padx=6)
    begin = ttk.Button(bar, text="Calibrate (10)", command=start)
    begin.pack(side="left", padx=6)
    check_btn = ttk.Button(bar, text="Quick test (5)", command=lambda: start(True))
    check_btn.pack(side="left", padx=6)
    reset_btn = ttk.Button(bar, text="Reset profile", command=reset)
    reset_btn.pack(side="left", padx=6)
    leave = ttk.Button(bar, text="Cancel", command=close)
    leave.pack(side="left", padx=6)
    top.protocol("WM_DELETE_WINDOW", close)
    top.bind("<Escape>", lambda _: close())
    top.bind("<Return>", lambda _: train_btn.invoke())
    top.lift()
    top.focus_force()
    poll()
