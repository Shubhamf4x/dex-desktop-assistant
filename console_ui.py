import os
import tkinter as tk
from math import sin
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from calibration import open_panel
from desktop import HELP
from reactor import BG, Visualizer

GOLD = "#ffb644"
INK = "#f7f2ec"
MUTED = "#aba6a0"
PANEL = "#101013"
EDGE = "#2b2928"
UI = "Segoe UI"


def icon(name, color, size=20):
    im = Image.new("RGBA", (96, 96))
    d = ImageDraw.Draw(im)

    def line(*pts, width=6):
        d.line(pts, fill=color, width=width, joint="curve")

    if name == "mic":
        d.rounded_rectangle((34, 8, 62, 58), 14, outline=color, width=7)
        d.arc((20, 18, 76, 72), 0, 180, fill=color, width=7)
        line(48, 71, 48, 86)
        line(33, 85, 63, 85)
    elif name == "chat":
        d.rounded_rectangle((10, 13, 86, 72), 16, outline=color, width=6)
        d.polygon([(24, 66), (24, 88), (49, 66)], fill=color)
        for i in (27, 45, 63):
            d.ellipse((i, 38, i + 7, 45), fill=color)
    elif name == "settings":
        for x, y in [(33, 22), (63, 48), (40, 74)]:
            line(10, y, x - 9, y)
            line(x + 9, y, 86, y)
            d.ellipse((x - 9, y - 9, x + 9, y + 9), outline=color, width=6)
    elif name == "send":
        line(48, 82, 48, 14, width=8)
        line(17, 45, 48, 13, 79, 45, width=8)
    elif name == "close":
        line(20, 20, 76, 76)
        line(20, 76, 76, 20)
    elif name == "logo":
        from dex_tray import brand

        im = brand(96, False)
    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS))


def button(parent, name, text, cmd, bg=BG):
    image = icon(name, INK, 19)
    b = tk.Button(
        parent,
        image=image,
        text=("  " + text) if text else "",
        compound="left",
        font=(UI, 11),
        bg=bg,
        fg=INK,
        activebackground=EDGE,
        activeforeground=GOLD,
        bd=0,
        relief="flat",
        highlightthickness=0,
        padx=10,
        pady=8,
        cursor="hand2",
        command=cmd,
    )
    b.image = image
    b.bind("<Enter>", lambda _: b.configure(fg=GOLD))
    b.bind("<Leave>", lambda _: b.configure(fg=INK))
    return b


def styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=PANEL, foreground=INK, font=(UI, 10))
    style.configure("TFrame", background=PANEL)
    style.configure("TButton", padding=(10, 7), background="#272528", borderwidth=0)
    style.map("TButton", background=[("active", "#3d352d")], foreground=[("disabled", "#81796e")])
    style.configure("TCheckbutton", background=PANEL, foreground=INK, indicatorbackground=GOLD)
    style.map(
        "TCheckbutton",
        indicatorbackground=[("selected", GOLD), ("!selected", "#343238")],
        background=[("active", PANEL)],
    )
    style.configure("TProgressbar", background=GOLD, troughcolor=EDGE, borderwidth=0)
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", EDGE)],
        foreground=[("readonly", INK)],
        selectbackground=[("readonly", EDGE)],
        selectforeground=[("readonly", INK)],
    )
    style.configure(
        "Vertical.TScrollbar", troughcolor=PANEL, background=EDGE, borderwidth=0, arrowsize=11
    )


def sidebar(app, body):
    app.panel = tk.Frame(body, bg=PANEL, width=322)
    app.panel.pack_propagate(False)
    top = tk.Frame(app.panel, bg=PANEL)
    top.pack(fill="x", padx=18, pady=(16, 12))
    title = tk.Label(top, bg=PANEL, fg=INK, font=(UI, 15, "bold"))
    title.pack(side="left")
    button(top, "close", "", lambda: toggle(None), PANEL).pack(side="right")
    chat = tk.Frame(app.panel, bg=PANEL)
    settings = tk.Frame(app.panel, bg=PANEL)
    current = [None]

    def toggle(section, force=False):
        if section == current[0] and not force:
            section = None
        current[0] = section
        chat.pack_forget()
        settings.pack_forget()
        if not section:
            app.panel.pack_forget()
        else:
            title.configure(text=section)
            app.panel.pack(side="right", fill="y", before=app.stage)
            (chat if section == "Chat" else settings).pack(
                fill="both", expand=True, padx=19, pady=(2, 18)
            )
        app.input.focus_set()

    app.toggle = toggle
    ttk.Button(chat, text="Show commands", command=lambda: app.append("Dex", HELP)).pack(
        side="bottom", fill="x"
    )
    app.log = tk.Text(
        chat,
        width=1,
        height=1,
        wrap="word",
        font=(UI, 11),
        bg=PANEL,
        fg=INK,
        bd=0,
        highlightthickness=0,
        state="disabled",
        spacing2=3,
        selectbackground="#724512",
    )
    scroll = ttk.Scrollbar(chat, command=app.log.yview)
    scroll.pack(side="right", fill="y", pady=12)
    app.log.configure(yscrollcommand=scroll.set)
    app.log.tag_configure("who", foreground=GOLD, font=(UI, 10, "bold"), spacing3=4)
    app.log.pack(side="left", expand=True, fill="both", pady=12)

    def label(text):
        tk.Label(settings, text=text, font=(UI, 10, "bold"), fg=MUTED, bg=PANEL).pack(
            anchor="w", pady=(7, 3)
        )

    label("Voice")
    ttk.Checkbutton(
        settings, text="Listen for Hey Dex", variable=app.wake_enabled, command=app.change_wake
    ).pack(anchor="w", pady=4)
    ttk.Checkbutton(settings, text="Speak replies", variable=app.spoken).pack(anchor="w", pady=4)
    row = ttk.Frame(settings)
    row.pack(fill="x", pady=(6, 0))
    ttk.Label(row, text="Michael · US").pack(side="left")
    ttk.Label(row, text="Speed", foreground=MUTED).pack(side="left", padx=(22, 0))
    speed = ttk.Combobox(
        row, values=["1.0×", "1.12×", "1.22×", "1.32×", "1.42×"], state="readonly", width=7
    )
    speed.set(str(app.playback.speed) + "×")
    speed.pack(side="right", padx=(6, 0))
    speed.bind("<<ComboboxSelected>>", lambda _: app.change_speed(speed.get()[:-1]))
    ttk.Button(settings, text="Preview voice", command=app.preview_voice).pack(
        fill="x", pady=(5, 0)
    )
    label("Microphone")
    app.picker = ttk.Combobox(
        settings, textvariable=app.device, values=list(app.devices), state="readonly", width=25
    )
    app.picker.pack(fill="x", ipady=4)
    app.picker.bind("<<ComboboxSelected>>", app.select_microphone)
    ttk.Progressbar(settings, maximum=60, variable=app.level, length=100).pack(
        fill="x", pady=(9, 3)
    )
    ttk.Label(settings, textvariable=app.level_label, foreground=MUTED).pack(anchor="w")
    ttk.Button(settings, text="Calibrate", command=lambda: open_panel(app)).pack(
        fill="x", pady=(7, 4)
    )
    ttk.Button(
        settings,
        text="Windows mic settings",
        command=lambda: os.startfile("ms-settings:privacy-microphone"),
    ).pack(fill="x")
    label("Shortcuts")
    ttk.Label(settings, textvariable=app.shortcut).pack(anchor="w")
    ttk.Button(settings, text="Add app", command=app.add_app).pack(fill="x", pady=5)


def build(app):
    root = app.root
    root.title("Dex")
    root.configure(bg=BG)
    root.geometry(
        f"{min(1060, root.winfo_screenwidth() - 64)}x{min(900, root.winfo_screenheight() - 92)}"
    )
    root.minsize(740, 590)
    styles(root)
    root.logo = icon("logo", GOLD, 32)
    root.iconphoto(True, root.logo)
    head = tk.Frame(root, bg=BG)
    head.pack(fill="x", padx=26, pady=(12, 0))
    tk.Label(
        head, image=root.logo, text="  D E X", compound="left", bg=BG, fg=INK, font=(UI, 16, "bold")
    ).pack(side="left")
    button(head, "settings", "Settings", lambda: app.toggle("Settings")).pack(side="right")
    button(head, "chat", "Chat", lambda: app.toggle("Chat")).pack(side="right", padx=13)
    body = tk.Frame(root, bg=BG)
    body.pack(fill="both", expand=True)
    app.stage = tk.Frame(body, bg=BG)
    app.stage.pack(side="left", fill="both", expand=True)
    app.level = tk.DoubleVar(value=0)
    app.level_label = tk.StringVar(value="Mic idle")
    app.shortcut = tk.StringVar(value="Ctrl+Alt+J  ·  Mic")
    app.status = tk.StringVar(value="Ready")
    sidebar(app, body)
    bottom = tk.Frame(app.stage, bg=BG)
    bottom.pack(side="bottom", fill="x", padx=22, pady=(0, 18))
    bar = tk.Canvas(bottom, height=60, bg=BG, highlightthickness=0)
    bar.pack(side="bottom", fill="x", pady=(12, 0))
    entry_bg = "#141416"
    draft = tk.StringVar()
    app.draft = draft
    app.input = tk.Entry(
        bar,
        textvariable=draft,
        bg=entry_bg,
        fg=INK,
        insertbackground=GOLD,
        font=(UI, 12),
        bd=0,
        selectbackground="#794b17",
        highlightthickness=0,
    )
    hint = tk.Label(
        bar, text="Message or command", bg=entry_bg, fg="#969493", font=(UI, 12), cursor="xterm"
    )
    hint.bind("<Button-1>", lambda _: app.input.focus_set())

    def hint_state(*_):
        if app.input.get():
            hint.place_forget()
        else:
            hint.place(in_=app.input, x=1, rely=0.5, anchor="w")

    draft.trace_add("write", hint_state)
    app.input.bind("<Return>", lambda _: app.send())
    app.mic_button = button(bar, "mic", "", app.listen, entry_bg)
    app.mic_button.configure(compound="none", width=39, height=38, padx=0, pady=0)
    app.mic_button.image = icon("mic", GOLD, 24)
    app.mic_button.configure(image=app.mic_button.image)
    app.mic_button.bind("<Enter>", lambda _: setattr(app, "mic_hover", True))
    app.mic_button.bind("<Leave>", lambda _: setattr(app, "mic_hover", False))
    send_icon = icon("send", BG, 22)
    bar.image = send_icon

    def layout(event):
        w = event.width
        x = max(2, (w - 690) // 2)
        bar.delete("shape")
        bar.create_line(
            x + 29, 30, w - x - 29, 30, width=58, capstyle="round", fill="#403b33", tags="shape"
        )
        bar.create_line(
            x + 29, 30, w - x - 29, 30, width=56, capstyle="round", fill=entry_bg, tags="shape"
        )
        bar.create_line(x + 59, 17, x + 59, 43, fill="#393531", tags="shape")
        app.input.place(x=x + 76, y=12, width=max(50, w - 2 * x - 140), height=36)
        app.mic_button.place(x=x + 13, y=10, width=39, height=40)
        bar.create_oval(w - x - 51, 9, w - x - 9, 51, fill=GOLD, outline="", tags=("shape", "send"))
        bar.create_image(w - x - 30, 30, image=send_icon, tags=("shape", "send"))
        hint_state()

    bar.bind("<Configure>", layout)
    bar.tag_bind("send", "<Button-1>", lambda _: app.send())
    bar.tag_bind("send", "<Enter>", lambda _: bar.configure(cursor="hand2"))
    bar.tag_bind("send", "<Leave>", lambda _: bar.configure(cursor=""))
    strip = tk.Frame(bottom, bg=BG)
    strip.pack()
    meters = []
    for side in ("left", "right"):
        meter = tk.Canvas(strip, width=57, height=26, bg=BG, highlightthickness=0)
        meter.pack(side=side, padx=12)
        meters.append(
            (
                meter,
                [
                    meter.create_line(0, 0, 0, 0, width=2, capstyle="round", fill=GOLD)
                    for _ in range(11)
                ],
            )
        )
    state = tk.Label(strip, bg=BG, fg="#f6c777", font=(UI, 12), justify="center")
    state.pack()
    bottom.bind("<Configure>", lambda e: state.configure(wraplength=max(150, e.width - 180)))

    def draw_meter(amp, playing, t):
        text = "Dex is speaking" if playing else app.status.get()
        if getattr(app, "mic_hover", False) and not app.busy:
            text = "Tap and say Hey Dex  ·  Ctrl+Alt+J"
        if app.recording:
            text = "Listening  ·  Start with Hey Dex"
        if state.cget("text") != text:
            state.configure(text=text)
        for side, (meter, bars) in enumerate(meters):
            for i, item in enumerate(bars):
                x = 4 + 5 * i if side else 53 - 5 * i
                a = (1 + sin(2 * t + i * 2.3 + side)) * 0.5
                h = 1 + (1 - i / 13) * (2.4 + amp * 9) * (0.23 + a * 0.77)
                meter.coords(item, x, 13 - h, x, 13 + h)

    app.draw_meter = draw_meter
    app.visual = Visualizer(app.stage, app)
    app.visual.pack(fill="both", expand=True)
    root.bind("<Escape>", lambda _: app.toggle(None))
    root.bind("<Control-comma>", lambda _: app.toggle("Settings"))
    app.input.focus_set()
