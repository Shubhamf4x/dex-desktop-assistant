import asyncio
import ctypes
import difflib
import functools
import json
import os
import random
import re
import shutil
import subprocess
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

from arithmetic import arithmetic_reply
from pc_status import (
    APP_NAMES,
    app_key,
    canonical_app,
    install_target,
    installation,
    spotify_intent,
    spotify_playback,
)
from personal import entries, personal_command, save
from screen_reader import clipboard_text, read_screen
from sites import WHITELISTED_SITES
from system_controls import system_command

WAKE_PREFIX = r"^(?:(?:hey\s+)?dex[\s,.:!-]+)?"
HELP = """Open Calculator · Open LocalSend · Open Downloads · Open GitHub
Open Calculator then minimize it · Open display settings
PC status · Battery level · Set volume to 30% · Brightness 50%
What's playing on Spotify? · Next song on Spotify
Read my screen · Summarize my clipboard · Explain my screen
Remind me in 15 minutes to stretch · List reminders · Cancel reminder 1
Remember my project is Atlas · What's my project? · Forget my project
Save routine work as open Notepad then open Calculator · Run routine work
List routines · Remove routine work · List shortcuts
Is Chrome installed? · Resume Spotify · Pause Spotify
List apps · Search for Saturn's moons · What time is it?
List files in Downloads · Find report in Documents
Create folder <name> in Documents · Copy <filename> from Downloads to Documents
List windows · Focus <window title> · Inspect <window title>
Click <control name> in <window title>
Type <text> in <window title> · Minimize, maximize or restore <window title>
Volume up · Volume down · Toggle mute · Play pause · Next track
Take a screenshot
Or just ask a question."""
FOLDERS = {
    "documents": "Personal",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "pictures": "My Pictures",
    "desktop": "Desktop",
}
ALIASES = {
    "calculator": "calc.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "explorer": "explorer.exe",
}
APP_QUIPS = {
    "calculator": (
        "What are we counting, bro? How many shits you've taken today?",
        "Bro, what did seven times eight do to you this time?",
        "Splitting the bill again? Just say you're broke, bro.",
    ),
    "notepad": ("Yeah, write it down. We both know you'll forget.",),
    "paint": ("Paint? Fuck it, let's see what you can do with a mouse.",),
    "explorer": ("Lost your own file again, bro?",),
}
DOCUMENT_TYPES = {
    ".pdf",
    ".txt",
    ".md",
    ".docx",
    ".xlsx",
    ".pptx",
    ".csv",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".wav",
    ".mp3",
    ".mp4",
}
MEDIA = {
    "volume up": 0xAF,
    "volume down": 0xAE,
    "toggle mute": 0xAD,
    "play pause": 0xB3,
    "next track": 0xB0,
    "previous track": 0xB1,
}


def folder(name):
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
    ) as key:
        return Path(os.path.expandvars(winreg.QueryValueEx(key, FOLDERS[name])[0]))


def portable_app(name):
    saved = entries("shortcut").get(name.casefold())
    if saved:
        return Path(saved)
    if canonical_app(name) == "localsend":
        path = folder("downloads") / "LocalSend" / "localsend_app.exe"
        if path.is_file():
            return path
    return None


def read_apps():
    command = "[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); @(Get-StartApps) | ConvertTo-Json -Compress"
    data = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-Command", command],
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=20,
    )
    catalog = {}
    for app in json.loads(data.decode("utf-8-sig")):
        catalog.setdefault(app["Name"].casefold(), []).append(app["AppID"])
    return catalog


apps = functools.lru_cache(maxsize=1)(read_apps)


def correction(name, options):
    suggestions = difflib.get_close_matches(name.casefold(), options, n=3, cutoff=0.5)
    if suggestions:
        return f"'{name}'? Creative spelling. Did you mean " + " or ".join(suggestions) + "?"
    return f"I need an exact name for '{name}'. Try 'list apps' or 'list windows'."


def simple_name(name):
    path = Path(name)
    if (
        not name.strip()
        or path.name != name
        or path.is_reserved()
        or name.endswith((" ", "."))
        or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
    ):
        raise ValueError("Use a single Windows filename, such as Notes.txt.")
    return name


def directory(location):
    if location.casefold() in FOLDERS:
        return folder(location.casefold())
    path = Path(location.strip('"'))
    if path.is_absolute() and path.is_dir():
        return path
    raise ValueError(
        "Use Documents, Pictures, Desktop, Downloads or the full path of an existing folder."
    )


def files_command(text):
    match = re.fullmatch(r"(list files|find (.+)|create folder (.+)) in (.+)", text, re.IGNORECASE)
    if match:
        _action, search, new_folder, location = match.groups()
        parent = directory(location)
        if new_folder:
            destination = parent / simple_name(new_folder)
            destination.mkdir()
            return f"Created {destination}"
        names = sorted(
            item.name
            for item in parent.iterdir()
            if not search or search.casefold() in item.name.casefold()
        )
        if not names:
            return f"No matching entries in {parent}."
        tail = f"\n… and {len(names) - 100} more." if len(names) > 100 else ""
        return "\n".join(names[:100]) + tail
    match = re.fullmatch(r"copy (.+) from (.+) to (.+)", text, re.IGNORECASE)
    if match:
        name, start, end = match.groups()
        source = directory(start) / simple_name(name)
        dest = directory(end) / name
        if not source.is_file():
            return f"I couldn't find the file {source}. Try 'list files in {start}'."
        with source.open("rb") as reader, dest.open("xb") as writer:
            try:
                shutil.copyfileobj(reader, writer)
                writer.flush()
            except OSError:
                writer.close()
                dest.unlink()
                raise
        return f"Copied to {dest}"
    return None


def open_target(name):
    path = Path(name.strip('"'))
    if path.is_absolute():
        if path.is_dir() or (path.suffix.casefold() in DOCUMENT_TYPES and path.is_file()):
            os.startfile(path)
            return f"Asked Windows to open {path}."
        return "That path needs to point to an existing folder or a supported document, image or media file."
    name = canonical_app(name)
    portable = portable_app(name)
    if portable:
        if not portable.is_file():
            return f"Shortcut {name} points to a missing app. Use Add app to update it."
        os.startfile(str(portable), cwd=str(portable.parent))
        return f"Launching {APP_NAMES.get(name, name)}."
    if name in ALIASES:
        os.startfile(ALIASES[name])
    elif name in FOLDERS:
        os.startfile(folder(name))
    elif name in WHITELISTED_SITES:
        if not webbrowser.open(WHITELISTED_SITES[name]):
            raise RuntimeError("Windows could not open the browser.")
    else:
        catalog = apps()
        ids = catalog.get(name) or catalog.get(APP_NAMES.get(name, name).casefold())
        if not ids:
            ids = [
                identifier
                for label, values in catalog.items()
                if app_key(label) == app_key(name)
                for identifier in values
            ]
        if not ids:
            return correction(
                name, {*catalog, *entries("shortcut"), *ALIASES, *FOLDERS, *WHITELISTED_SITES}
            )
        if len(ids) != 1:
            return "Several installed apps share that name. Use the Start menu to pick one."
        os.startfile(r"shell:AppsFolder" + "\\" + ids[0])
    return f"Asked Windows to open {name}."


def repair_spoken_launch(text):

    match = re.fullmatch(
        WAKE_PREFIX
        + r"(?:or[ -]band|oh[ -]pen|o[ -]pen|openness|open(?: up)?)[,\s]+(?:(?:the|my)\s+)?(.+?)"
        r"(?:,?\s+please)?[.?!]*",
        text.strip(),
        re.IGNORECASE,
    )
    if match:
        name = canonical_app(match[1].casefold())
        if name in {*ALIASES, *FOLDERS, *WHITELISTED_SITES, "localsend", "spotify"}:
            return "Open " + name
    return text


def windows():
    from pywinauto import Desktop

    return [
        w
        for w in Desktop(backend="uia").windows()
        if w.window_text().strip() and w.element_info.process_id != os.getpid()
    ]


def window_action(verb, title, label=None):
    available = windows()
    titles = [w.window_text() for w in available]
    if verb == "list":
        return "\n".join(titles) or "There are no other visible windows."
    matches = [w for w in available if w.window_text().casefold() == title.casefold()]
    if not matches:
        matches = [w for w in available if title.casefold() in w.window_text().casefold()]
    if not matches and verb in {"focus", "minimize", "maximize", "restore"}:
        for _ in range(8):
            time.sleep(0.2)
            matches = [w for w in windows() if title.casefold() in w.window_text().casefold()]
            if matches:
                break
    if len(matches) != 1:
        return "Pick a unique window title. Visible windows include\n" + "\n".join(titles)
    window = matches[0]
    if verb in {"minimize", "maximize", "restore"}:
        getattr(window, verb)()
        return f"Applied {verb} to {window.window_text()}."
    if verb == "focus":
        window.set_focus()
        return "Focused " + window.window_text()
    controls = [
        c for c in window.descendants() if c.element_info.name and c.is_visible() and c.is_enabled()
    ]
    if verb == "type":
        editors = [
            c
            for c in window.descendants()
            if c.element_info.control_type in {"Edit", "Document"}
            and c.is_visible()
            and c.is_enabled()
            and not c.element_info.element.CurrentIsPassword
        ]
        if len(editors) != 1:
            return "I need a window with one visible text editor. Give me a more specific target."
        from pywinauto.uia_defines import NoPatternInterfaceError

        try:
            value = editors[0].iface_value
        except NoPatternInterfaceError:
            return "This editor does not expose editable text to Windows automation."
        if value.CurrentIsReadOnly:
            return "That editor is read-only."
        updated = value.CurrentValue + label
        value.SetValue(updated)
        if value.CurrentValue != updated:
            return "The editor did not retain the requested text. Check the window."
        return f"Appended text to {window.window_text()}."
    if verb == "inspect":
        names = list(dict.fromkeys(c.element_info.name for c in controls))
        return "\n".join(names[:100]) or "This window exposes no named controls."
    targets = [
        c
        for c in controls
        if c.element_info.name.casefold() == label.casefold()
        and c.element_info.control_type in {"Button", "MenuItem", "Hyperlink", "SplitButton"}
    ]
    if len(targets) != 1:
        return "I need one matching clickable control. Try 'inspect " + window.window_text() + "'."
    targets[0].iface_invoke.Invoke()
    return f"Invoked {label} in {window.window_text()}."


def sequence(text):
    if text.casefold().startswith(("type ", "search ", "remember ", "remind ", "copy ", "find ")):
        return [text]
    return re.split(
        r"(?:[,.;?]?\s+(?:and then|then|and)\s+|[.?!]\s+(?=(?:open|launch|start) it\b))"
        r"(?=(?:open|launch|start|check|show|play|resume|pause|"
        r"set|mute|unmute|minimize|maximize|focus|restore|take|remind|list|what|is|turn|"
        r"battery|brightness|volume|pc status|next track|previous track)\b)",
        text,
        flags=re.IGNORECASE,
    )


CAPABILITIES = (
    "I run locally on your PC using Qwen 2.5 for chat. I can launch apps, control Spotify, "
    "check your battery, manage windows and set reminders. I use your Windows account's permissions "
    "and only run supported commands. Type 'help' for the list."
)


def asks_about_dex(text):
    question = text.casefold().replace("’", "'")
    return bool(
        re.match(
            r"^(?:(?:so|well|okay|ok|tell me)[, ]+)*(?:what|how|do you|are you|"
            r"can you tell me|which|who|describe|explain|tell me)\b",
            question,
        )
        and re.search(
            r"\b(?:what (?:else )?can you do|your (?:skills|capabilities|abilities)|"
            r"how much can you do|what(?:'re| are) you (?:based|capable|built)|"
            r"what (?:model|ai) (?:are|do) you|do you have (?:any )?skills|"
            r"do you have (?:my |full |any )?(?:windows|pc|computer) access|"
            r"do you have access to (?:my |this )?(?:windows|pc|computer))\b",
            question,
        )
    )


def respond(message, chat, announce=None):
    text = re.sub(
        WAKE_PREFIX + r"(?:(?:can|could|would) you )?(?:please )?",
        "",
        message.strip(),
        flags=re.IGNORECASE,
    )
    if asks_about_dex(message) or asks_about_dex(text):
        return CAPABILITIES

    reading = re.fullmatch(
        r"(read|summarize|summarise|explain) (?:my |the )?(screen|clipboard)[.?!]*",
        text,
        re.IGNORECASE,
    )
    if reading:
        source = reading[2].casefold()
        content = asyncio.run(read_screen()) if source == "screen" else clipboard_text()
        if not content.strip():
            return f"I couldn't read any text from the {source}."
        if reading[1].casefold() == "read":
            return content
        return chat.summarize(content, reading[1].casefold())
    routine = re.fullmatch(r"(?:save|create) routine ([\w -]{1,48}) as (.+)", text, re.IGNORECASE)
    run = re.fullmatch(r"(?:run|start) routine ([\w -]{1,48})[.!?]*", text, re.IGNORECASE)
    if routine:
        if len(sequence(routine[2])) > 6:
            return "Give me up to six steps at a time."
        save("routine", routine[1], routine[2])
        return f"Saved routine {routine[1]}."
    if run:
        text = entries("routine").get(run[1].casefold())
        if not text:
            return "I couldn't find that routine. Try 'list routines'."
    parts = sequence(text)
    if len(parts) > 6:
        return "Give me up to six steps at a time."
    results = []
    for part in parts:
        try:
            result = dispatch(part, chat, proposed=bool(run or len(parts) > 1), announce=announce)
        except Exception as exc:
            if not results:
                raise
            results.append(f"Stopped at {part}: {exc}")
            break
        results.append(result)
        if (
            result.startswith(
                (
                    "That command form",
                    "I need ",
                    "I couldn't",
                    "Pick a unique",
                    "Several installed",
                    "That path",
                    "Shortcut ",
                    "Start a track",
                    "Spotify declined",
                )
            )
            or "Did you mean " in result
        ):
            break
    answer = "\n".join(results)
    return answer


def dispatch(message, chat, proposed=False, announce=None):
    clean = re.sub(
        WAKE_PREFIX + r"(?:(?:can|could|would) you )?(?:please )?",
        "",
        message.strip(),
        flags=re.IGNORECASE,
    )
    clean = repair_spoken_launch(clean)
    cmd = clean.rstrip(".?!").strip().casefold()
    if not proposed or cmd.startswith(("remind me ", "set a timer ", "set timer ")):
        reply = personal_command(clean)
        if reply is not None:
            return reply
    reply = system_command(cmd)
    if reply is not None:
        return reply
    if cmd in {
        "what's playing",
        "what is playing",
        "what song is playing",
        "now playing",
        "what's playing on spotify",
        "what is playing on spotify",
        "what song is playing on spotify",
    }:
        chat.last_spotify = True
        return asyncio.run(spotify_playback("info"))
    skip = re.fullmatch(r"(?:skip to (?:the )?)?(next|previous) (?:song|track) on spotify", cmd)
    if skip:
        return asyncio.run(spotify_playback(skip[1]))
    if cmd in {"open it", "launch it", "start it"} and chat.last_install_check:
        clean = cmd = "open " + chat.last_install_check
    target = install_target(cmd, chat.last_install_check)
    playback = spotify_intent(cmd, chat.last_spotify)
    chat.last_install_check = target
    chat.last_spotify = (
        bool(playback)
        or target == "spotify"
        or cmd
        in {
            "open spotify",
            "launch spotify",
            "start spotify",
            "spotify is open",
            "spotify is already open",
        }
    )
    if target:
        return installation(target, read_apps, portable_app(target))
    if playback:
        return asyncio.run(spotify_playback(playback))
    if re.search(r"\bspotify\b", cmd) and re.search(r"\b(?:play|pause|resume|unpause)\b", cmd):
        if not cmd.startswith(("search ", "type ", "find ", "copy ", "click ", "open ")):
            return "For the current track, say 'resume Spotify' or 'pause Spotify'."
    reminder = re.fullmatch(
        r"i (?:just |already )?(?:told|asked) you to ((?:open|launch|start|bring up) .+?)"
        r"(?:,?\s+not to(?:\s+.*)?)?[.?!…]*",
        cmd,
    )
    if reminder and not re.search(r"\b(?:but|unless|instead|don't|never)\b", reminder[1]):
        cmd = reminder[1]
        clean = cmd
    if cmd in {"help", "commands", "what can you do"}:
        return HELP
    calculation = arithmetic_reply(cmd)
    if calculation is not None:
        return calculation
    try:
        file_reply = files_command(clean)
    except FileExistsError as exc:
        return f"That name is taken: {exc.filename}. Choose another name."
    if file_reply is not None:
        return file_reply
    if cmd == "list apps":
        apps.cache_clear()
        catalog = set(apps()) | ALIASES.keys() | entries("shortcut").keys()
        if portable_app("localsend"):
            catalog.add("localsend")
        return ", ".join(sorted(catalog))
    if cmd in {"what time is it", "time", "what's the time"}:
        return datetime.now().strftime("It's %I:%M %p.")
    match = re.fullmatch(r"(?:open(?: up)?|launch|start|bring up|pull up) (.+)", cmd)
    if match:
        original = re.sub(
            r"^(?:open(?: up)?|launch|start|bring up|pull up)\s+", "", clean, flags=re.IGNORECASE
        )
        if Path(original.strip('"')).is_absolute():
            return open_target(original)
        target = match[1]
        spoken_name = re.sub(r"^(?:the|my) ", "", re.sub(r",?\s+please$", "", target))
        spoken_name = canonical_app(spoken_name.removesuffix(" app"))
        if spoken_name in {
            *ALIASES,
            *FOLDERS,
            *WHITELISTED_SITES,
            *entries("shortcut"),
            "localsend",
            "spotify",
        }:
            target = spoken_name
        if announce and target in APP_QUIPS:
            announce(random.choice(APP_QUIPS[target]))
        outcome = open_target(target)
        if outcome.startswith(("Launching ", "Asked Windows to open ")):
            chat.last_window = target
        return outcome
    match = re.fullmatch(r"search (?:for )?(.+)", cmd)
    if match:
        if webbrowser.open("https://www.google.com/search?q=" + quote_plus(match[1])):
            return "Opened a search for " + match[1] + "."
        raise RuntimeError("Windows could not open the browser.")
    if cmd in MEDIA:
        key = MEDIA[cmd]
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)
        return f"Sent the {cmd} media key."
    if cmd in {"take a screenshot", "screenshot"}:
        from PIL import ImageGrab

        path = folder("pictures") / ("Dex-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".png")
        ImageGrab.grab(all_screens=True).save(path)
        return f"Screenshot saved to {path}"
    if cmd == "list windows":
        return window_action("list", "")
    match = re.fullmatch(r"(focus|inspect|minimize|maximize|restore) (.+)", cmd)
    if match:
        title = chat.last_window if match[2] in {"it", "that window", "that app"} else match[2]
        if not title:
            return "I need a window name first."
        return window_action(match[1], title)
    match = re.fullmatch(r"click (.+?) in (.+)", cmd)
    if match:
        return window_action("click", match[2], match[1])
    match = re.fullmatch(r"type (.+) in (.+)", clean, re.IGNORECASE)
    if match:
        return window_action("type", match[2], match[1])
    if cmd.split(" ", 1)[0] in {"open", "launch", "click", "focus", "inspect", "search"}:
        return "A verb and no usable target. Ambitious. Type 'help' for the command forms."
    if proposed:
        return "That command form is unavailable. Type 'help' to see the supported forms."

    return chat.answer(message, HELP)
