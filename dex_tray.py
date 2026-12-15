import threading

import pystray
import win32api
import win32event
import winerror
from PIL import Image, ImageDraw


def claim_session(hidden):

    event = win32event.CreateEvent(None, False, False, r"Local\DexAssistant.Show")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        if not hidden:
            win32event.SetEvent(event)
        return None
    return event


def brand(size=64, background=True):
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    if background:
        draw.rounded_rectangle((0, 0, 255, 255), radius=56, fill="#0d0b0b")
    draw.pieslice((24, 34, 224, 222), -90, 90, fill="#ffad32")
    draw.rectangle((44, 34, 125, 222), fill="#ffad32")
    draw.pieslice((63, 73, 185, 183), -90, 90, fill="#0d0b0b")
    draw.rectangle((82, 73, 125, 183), fill="#0d0b0b")
    draw.ellipse((105, 108, 145, 148), fill="#ffe6a8")
    return image.resize((size, size), Image.Resampling.LANCZOS)


class DexTray:
    def __init__(self, events, show_event, enabled):
        self.show_event = show_event
        self.enabled = enabled
        self.events = events
        item = pystray.MenuItem
        menu = pystray.Menu(
            item("Open Dex", lambda: events.put(("show", None)), default=True),
            item(
                "Listen for Hey Dex",
                lambda: events.put(("toggle_wake", None)),
                checked=lambda _: self.enabled,
            ),
            item("Exit Dex", lambda: events.put(("quit", None))),
        )
        self.icon = pystray.Icon("Dex", brand(), "Dex", menu)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            self.icon.run()
        except Exception as exc:
            self.events.put(("tray_error", str(exc)))

    def restore_requested(self):
        return win32event.WaitForSingleObject(self.show_event, 0) == win32event.WAIT_OBJECT_0

    def update(self, enabled, awake):
        self.enabled = enabled
        if not enabled:
            self.icon.title = "Dex · Microphone off"
        elif awake:
            self.icon.title = "Dex · Listening for Hey Dex"
        else:
            self.icon.title = "Dex · Say Hey Dex, time to wake up"
        if self.icon.visible:
            self.icon.update_menu()

    def stop(self):
        self.icon.stop()
