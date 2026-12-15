import ctypes
import threading
from ctypes import wintypes


class VoiceHotkey:
    def __init__(self, events):
        self.events = events
        self.thread_id = None
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        user = ctypes.windll.user32

        if not user.RegisterHotKey(None, 1, 0x4003, ord("J")):
            self.events.put(("hotkey", "Shortcut unavailable"))
            return
        self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        message = wintypes.MSG()
        try:
            while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == 0x0312:
                    self.events.put(("listen", None))
        finally:
            user.UnregisterHotKey(None, 1)
            self.thread_id = None

    def close(self):
        if self.thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
