import logging
import time
import tkinter as tk
from math import cos, pi, sin, tau

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk

BG = "#060608"


def palette():
    stops = np.array(
        [
            [6, 6, 8],
            [24, 11, 7],
            [75, 28, 5],
            [163, 66, 9],
            [249, 133, 25],
            [255, 188, 63],
            [255, 224, 132],
            [255, 250, 201],
            [255, 255, 248],
        ]
    )
    return (
        np.stack(
            [
                np.interp(np.arange(256), [0, 12, 37, 75, 119, 162, 196, 232, 255], c)
                for c in stops.T
            ],
            axis=1,
        )
        .astype("uint8")
        .flatten()
        .tolist()
    )


GOLD = palette()


class Reactor:
    def __init__(self, size):
        self.size = size
        self.c = size / 2
        self.r = size * 0.378
        y, x = np.ogrid[:size, :size]
        d = np.hypot(x - self.c, y - self.c) / self.r

        def mask(a):
            return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))

        self.aura = mask(
            65 * np.exp(-3 * d * d)
            + 18 * np.exp(-(((d - 0.88) * 13) ** 2))
            + 15 * np.exp(-(((d - 0.57) * 9) ** 2))
            + 135 * np.exp(-11 * d)
        )
        self.flare = mask(
            160 * np.exp(-4.8 * d)
            + 170 * np.exp(-60 * d * d)
            + 18 * np.exp(-(((d - 0.78) * 6) ** 2))
        )
        rng = np.random.default_rng(82)
        self.theta = np.linspace(0, tau, 260)
        self.stars = Image.new("L", (size, size))
        draw = ImageDraw.Draw(self.stars)
        for radius, spread, count, power in [
            (1.01, 0.064, 3600, 120),
            (0.81, 0.035, 1000, 98),
            (0.51, 0.16, 1900, 85),
            (1.13, 0.16, 850, 67),
        ]:
            for a, d, b in zip(
                rng.uniform(0, tau, count),
                rng.normal(radius, spread, count),
                rng.power(0.65, count) * power,
            ):
                if d > 1.36:
                    continue
                pt = self.pt(a, d)
                draw.point(pt, int(b))
                if b > 98:
                    draw.line([pt, self.pt(a + 0.01, d)], int(b), 2)
        self.stars = ImageChops.add(self.stars, self.stars.filter(ImageFilter.BoxBlur(1)))
        self.spark = rng.uniform(0, tau, 310)
        self.speed = rng.uniform(0.08, 0.38, 310)
        self.distance = rng.normal(1.02, 0.085, 310)
        self.rays = [
            (0.07, 0.89),
            (0.54, 1.22),
            (0.66, 0.94),
            (1.26, 1.12),
            (1.78, 0.85),
            (2.24, 1.25),
            (2.71, 0.84),
            (3.39, 1.18),
            (3.94, 1.01),
            (4.07, 0.95),
            (4.39, 0.8),
            (4.99, 1.21),
            (5.68, 0.86),
        ]
        self.rings = [
            (0.99, 0.08, 1.44, 3.8, 134),
            (0.99, 1.56, 2.15, 1.8, 88),
            (0.99, 2.33, 3.38, 1, 107),
            (0.99, 4.31, 6.25, 1, 106),
            (0.945, 1.09, 4.21, 1.5, 94),
            (0.945, 4.35, 5.57, 3, 141),
            (0.84, 0.36, 3.54, 1, 93),
            (0.84, 4.14, 6.58, 2.7, 113),
            (0.76, 0.4, 2.3, 2, 108),
            (0.76, 2.51, 6.4, 1, 83),
            (0.6, 0.36, 3.0, 1, 82),
            (0.6, 3.3, 6.47, 1, 71),
        ]
        self.ticks = Image.new("L", (size, size))
        grid = ImageDraw.Draw(self.ticks)
        for i in range(240):
            a = tau * i / 240
            grid.line(
                [self.pt(a, 1.125), self.pt(a, 1.125 + (0.04 if i % 10 == 0 else 0.012))],
                80 if i % 10 == 0 else 34,
            )
        for a in [0, pi / 2, pi, pi * 1.5]:
            grid.line([self.pt(a, 1.19), self.pt(a, 1.29)], 63)
            grid.line([self.pt(a - 0.018, 1.24), self.pt(a + 0.018, 1.24)], 63)

    def pt(self, a, r):
        return (self.c + self.r * r * cos(a), self.c + self.r * r * sin(a))

    def frame(self, t, level=0, speaking=False):
        c, r, n = self.c, self.r, self.size
        breath = (1 + sin(t * 1.75)) * 0.5
        pulse = level**0.8
        layer = Image.new("L", (n, n))
        draw = ImageDraw.Draw(layer)
        for a, v, d in zip(self.spark, self.speed, self.distance):
            theta = a + t * v
            distance = d + (0.026 + 0.085 * pulse) * sin(t * 1.8 + a * 17)
            b = 76 + int(63 * sin(t * 2.6 + a * 40))
            draw.line([self.pt(theta, distance), self.pt(theta + 0.009, distance)], b)
        for i, (rad, a, b, width, color) in enumerate(self.rings):
            phase = t * (0.21 if i < 4 else -0.32 if i < 6 else 0.14 if i < 8 else -0.18)
            radius = r * (rad + 0.012 * pulse * sin(i + t * 5))
            draw.arc(
                (c - radius, c - radius, c + radius, c + radius),
                (a + phase) * 180 / pi,
                (b + phase) * 180 / pi,
                color,
                max(1, round(width * n / 480)),
            )
        for i in range(15):
            a = self.theta
            z = i * 2.4 + t * 0.33
            rad = (
                0.65 + 0.06 * sin(i + t * 0.94) + (0.028 + 0.09 * pulse) * np.sin(5 * a + z + t * 2)
            )
            x = np.cos(a) * rad
            y = np.sin(a) * rad * (0.58 + 0.35 * sin(2 * z + t * 0.53))
            pts = np.column_stack(
                (c + r * (x * cos(z) - y * sin(z)), c + r * (x * sin(z) + y * cos(z)))
            )
            draw.line(pts.astype(np.float32).flatten().tolist(), 35 + i * 3)

        for i in range(4):
            a = self.theta
            wave = np.sin(17 * a + t * 4 + i * 0.3) * np.cos(9 * a - t * 3) + 0.5 * np.sin(
                45 * a + t * 2
            )
            rad = 0.705 + i * 0.009 + (0.009 + pulse * (0.11 if speaking else 0.075)) * wave
            pts = np.column_stack((c + r * rad * np.cos(a), c + r * rad * np.sin(a)))
            draw.line(pts.flatten().tolist(), 65 + 12 * i)
        for i, (angle, length) in enumerate(self.rays):
            a = angle + 0.13 * t + 0.025 * sin(t + i)
            end = length + 0.08 * pulse
            draw.line(
                [(c, c), self.pt(a, end)],
                int(91 + 34 * sin(t * 1.9 + i) + pulse * 32),
                2 if i in (1, 7, 11) else 1,
            )
            x, y = self.pt(a, end)
            draw.ellipse((x - 1, y - 1, x + 1, y + 1), 158)

        blur = layer.filter(ImageFilter.BoxBlur(max(1, n / 220)))
        field = ImageChops.add(self.aura, self.stars)
        field = ImageChops.add(field, self.ticks)
        field = ImageChops.add(field, blur.filter(ImageFilter.BoxBlur(n / 70)))
        field = ImageChops.add(field, blur)
        field = ImageChops.add(field, layer)
        core = 0.42 + 0.17 * breath + pulse * (1.34 if speaking else 1.04)
        field = ImageChops.add(field, self.flare.point(lambda x: x * core))
        if pulse:
            field = field.point(lambda x: x * (1 + pulse * 0.26))
        field = field.filter(ImageFilter.GaussianBlur(0.51))
        field.putpalette(GOLD)
        return field.convert("RGB")


class Visualizer(tk.Canvas):
    def __init__(self, master, app):
        super().__init__(master, bg=BG, highlightthickness=0, width=1, height=1)
        self.app = app
        self.orb = None
        self.gpu = None
        self.attempted = False
        self.epoch = time.monotonic()
        self.light = 0
        self.noise = -55.0
        self.item = self.create_image(0, 0)
        self.after(30, self.tick)

    def tick(self):
        if not self.winfo_viewable() or self.winfo_height() < 60:
            self.after(250, self.tick)
            return
        start = time.monotonic()
        w, h = self.winfo_width(), self.winfo_height()
        size = min(w, h, 1200) // 8 * 8
        if size < 48:
            self.after(120, self.tick)
            return
        if not self.attempted:
            self.attempted = True
            try:
                from orb3d import Orbit

                self.gpu = Orbit()
                logging.getLogger("dex.listener").info(
                    "3D renderer: %s", self.gpu.ctx.info["GL_RENDERER"]
                )
            except Exception:
                logging.getLogger("dex.listener").exception("OpenGL unavailable")
        app = self.app
        playing, amp = app.playback.read()
        if not playing:
            db = app.level.get() - 60
            if not app.busy or app.recording:
                self.noise += (db - self.noise) * (0.13 if db < self.noise else 0.004)
                floor = min(-38, max(-53, self.noise + 6))
                amp = max(0, min(1, (db - floor) / max(14, -24 - floor)))
            else:
                amp = 0
        self.light += (amp - self.light) * (0.72 if amp > self.light else 0.24)
        if self.light < 0.015:
            self.light = 0
        phase = start - self.epoch
        if self.gpu:
            try:
                frame = self.gpu.frame(size, phase, self.light, playing)
            except Exception:
                logging.getLogger("dex.listener").exception("Using CPU animation")
                self.gpu = None
        if not self.gpu:
            size = min(size, 864)
            if not self.orb or self.orb.size != size:
                self.orb = Reactor(size)
            frame = self.orb.frame(phase, self.light, playing)
        self.photo = ImageTk.PhotoImage(frame)
        self.coords(self.item, w // 2, h // 2)
        self.itemconfigure(self.item, image=self.photo)
        app.draw_meter(self.light, playing, phase)
        self.after(
            max(5, (22 if self.light else 48) - int((time.monotonic() - start) * 1000)), self.tick
        )
