import os
import re
from pathlib import Path

import psutil

SETTINGS = {
    "bluetooth": "bluetooth",
    "wi-fi": "network-wifi",
    "wifi": "network-wifi",
    "display": "display",
    "sound": "sound",
    "audio": "sound",
    "battery": "powersleep",
    "microphone": "privacy-microphone",
    "windows update": "windowsupdate",
    "installed apps": "appsfeatures",
    "storage": "storagesense",
    "network": "network",
}


def audio_level(level=None, mute=None):
    from pycaw.pycaw import AudioUtilities

    speakers = AudioUtilities.GetSpeakers()
    if not speakers:
        return "Windows has no default speaker."
    endpoint = speakers.EndpointVolume
    if level is not None:
        endpoint.SetMasterVolumeLevelScalar(level / 100, None)
    if mute is not None:
        endpoint.SetMute(int(mute), None)
    percent = round(endpoint.GetMasterVolumeLevelScalar() * 100)
    suffix = " (muted)" if endpoint.GetMute() else ""
    return f"Volume {percent}%{suffix}."


def display_level(level=None):
    import screen_brightness_control as screen

    try:
        if level is not None:
            screen.set_brightness(level, display=0)
        actual = screen.get_brightness(display=0)[0]
        return f"Brightness {actual}%."
    except (screen.ScreenBrightnessError, LookupError, OSError):
        return "Windows couldn't control the first display. Try 'open display settings'."


def system_command(cmd):
    match = re.fullmatch(r"open (?:windows )?(?:(.+?) )?settings", cmd)
    if match:
        topic = match[1]
        if topic and topic not in SETTINGS:
            return "Which setting? Try " + ", ".join(SETTINGS) + "."
        os.startfile("ms-settings:" + SETTINGS.get(topic, ""))
        return "Opening Windows settings."
    if re.fullmatch(
        r"(?:what's |what is |check |show )?(?:my |the )?(?:pc |system )?(?:status|health|stats|usage|system info)",
        cmd,
    ):
        ram = psutil.virtual_memory().percent
        cpu = psutil.cpu_percent(interval=0.15)
        free = psutil.disk_usage(Path.home().anchor).free / 2**30
        return f"CPU {cpu:.0f}%, RAM {ram:.0f}%, {free:.1f} GB free on {Path.home().drive}"
    if re.fullmatch(
        r"(?:how much |what(?:'s| is) |check |show )?(?:my |the )?(?:laptop )?battery(?: level| status| percentage| is left| left| do i have(?: left)?)?",
        cmd,
    ):
        battery = psutil.sensors_battery()
        if battery is None:
            return "Windows reports no battery."
        power = "plugged in" if battery.power_plugged else "on battery"
        return f"Battery {battery.percent:.0f}%, {power}."
    if re.fullmatch(
        r"(?:how much )?(?:free |available )?(?:disk space|storage)(?: is left| left| do i have(?: left)?)?",
        cmd,
    ):
        disk = psutil.disk_usage(Path.home().anchor)
        return f"{disk.free / 2**30:.1f} of {disk.total / 2**30:.1f} GB free on {Path.home().drive}"
    match = re.fullmatch(r"(mute|unmute)(?: (?:my |the )?(?:sound|volume|speakers|pc|audio))?", cmd)
    if match:
        return audio_level(mute=match[1] == "mute")
    match = re.fullmatch(
        r"(?:(?:set|change|turn|check|show|what's|what is) )?(?:my |the )?"
        r"(?:system |screen |speaker )?(volume|brightness)(?: level)?"
        r"(?: (?:to |at )?(-?\d{1,3})(?:\s*%| percent)?)?",
        cmd,
    )
    if match:
        level = int(match[2]) if match[2] else None
        if level is not None and not 0 <= level <= 100:
            return "Pick a percentage between 0 and 100."
        return audio_level(level) if match[1] == "volume" else display_level(level)
    return None
