import asyncio
import os
import re
import winreg
from pathlib import Path

APP_NAMES = {
    "chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "vscode": "Visual Studio Code",
    "spotify": "Spotify",
    "firefox": "Mozilla Firefox",
    "localsend": "LocalSend",
}


def app_key(name):
    return re.sub(r"[\s_-]+", "", name.casefold())


def canonical_app(name):
    key = app_key(name)
    return key if key in APP_NAMES else name


def install_target(text, previous):
    if text.startswith(("type ", "search ", "find ", "copy ", "open ", "click ")):
        return None
    if re.search(r"\b(?:don't|do not|never)\s+(?:check|verify)\b", text):
        return None
    patterns = (
        r"^(?:no folder,? (?:but )?|no,? (?:i meant? )?)?([\w +#-]+?) is an? (?:app|application|program) installed\b",
        r"^(?:is|was) (.+?) (?:already )?installed\b",
        r"\b(?:i have|i've got|we have|check (?:if|whether) i have) (.+?) installed\b",
        r"\b(?:is|whether|if) (.+?) (?:is |was )?(?:already )?installed\b",
        r"\bis (.+?) on (?:my|this) (?:pc|computer|system)\b",
        r"^(?:check|verify) (.+?) installation\b",
        r"\bdo i have (.+?) on (?:my|this) (?:pc|computer|system)[?.!]*$",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            name = match[1].strip(" ?.!").removeprefix("the ")
            if name == "it":
                return previous
            if 0 < len(name) <= 80 and re.fullmatch(r"[\w .+#()-]+", name):
                return canonical_app(name)
    if previous and re.search(
        r"\b(?:check (?:it|again)|is it installed|check whether it is installed)\b", text
    ):
        return previous
    if text.startswith("do i have "):
        name = canonical_app(text.removeprefix("do i have "))
        if name in APP_NAMES or name in {app.casefold() for app in APP_NAMES.values()}:
            return name
    return None


def registered_apps():
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(
                    hive,
                    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                    0,
                    winreg.KEY_READ | view,
                ) as root:
                    for index in range(winreg.QueryInfoKey(root)[0]):
                        try:
                            with winreg.OpenKey(root, winreg.EnumKey(root, index)) as item:
                                yield winreg.QueryValueEx(item, "DisplayName")[0]
                        except OSError:
                            continue
            except OSError:
                continue


def installation(name, start_apps, portable=None):
    name = canonical_app(name)
    display = APP_NAMES.get(name, name.title())
    if portable:
        if portable.is_file():
            return f"Yep, {display} is available on this PC."
        return f"Shortcut {display} points to a missing app."
    if display.casefold() == "google chrome":
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(
                        hive,
                        r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe",
                        0,
                        winreg.KEY_READ | view,
                    ) as key:
                        exe = winreg.QueryValueEx(key, None)[0].strip('"')
                        if Path(os.path.expandvars(exe)).is_file():
                            return "Yep, Google Chrome is installed."
                except OSError:
                    continue
        for base in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
            if (
                base in os.environ
                and (Path(os.environ[base]) / "Google/Chrome/Application/chrome.exe").is_file()
            ):
                return "Yep, Google Chrome is installed."

    target = re.compile(
        re.escape(display) + r"(?:[ -]+(?:\d+[\d.]*|\(?(?:x64|x86|64-bit|32-bit)\)?))*$",
        re.IGNORECASE,
    )
    if any(target.fullmatch(item) for item in registered_apps() if isinstance(item, str)):
        return f"Yep, {display} is installed."
    if any(target.fullmatch(item) or app_key(item) == app_key(display) for item in start_apps()):
        return f"Yep, {display} is installed."
    return f"I couldn't find {display} on this PC."


def spotify_intent(text, recent_spotify):
    text = text.replace("’", "'")
    if text.startswith(("type ", "search ", "find ", "copy ", "click ", "how ", "why ")):
        return None
    if re.search(
        r"\b(?:don't|do not|never|shouldn't|can't)\s+(?:\w+\s+){0,2}(?:play|pause|resume|unpause)\b",
        text,
    ):
        return None
    text = re.sub(r"\bspot[ -]ify\b", "spotify", text)

    text = re.sub(r"\bcurrent post (?=music|song|track)", "current paused ", text)
    explicit = re.search(r"\bspotify\b", text)
    music = re.fullmatch(
        r"(?:play|resume|pause|unpause) (?:(?:the|my|current|paused) )*music", text
    )
    if not (explicit or recent_spotify or music):
        return None
    for clause in reversed(re.split(r"[.!?;,]+", text)):
        clause = re.sub(
            r"^spotify (?:is (?:already )?(?:open|paused) (?:so )?)?", "", clause.strip()
        )
        clause = re.sub(r"^(?:it's|it is) paused (?:right )?now (?:so )?", "", clause)
        clause = re.sub(
            r"^(?:(?:so|please|just|now|i mean|can you|could you|would you|i want you to|"
            r"i'm in to|i(?:'m| am) (?:saying|asking)(?: you)? to|i (?:told|asked) you to)\s+)+",
            "",
            clause,
        )
        match = re.fullmatch(
            r"(play|resume|unpause|pause)"
            r"(?:\s+(?:the|my|some|current|currently|paused|playing|spotify|it|music|song|track|playback))*"
            r"(?:\s+to play)?(?:\s+(?:on|in|from) spotify)?"
            r"(?:\s+(?:which is|that is|that's) (?:currently )?paused)?"
            r"(?:\s+(?:now|please|again))*",
            clause,
        )
        if match:
            return "pause" if match[1] == "pause" else "play"
    return None


async def spotify_playback(action):
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
    )
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )

    manager = await Manager.request_async()
    sessions = [
        s
        for s in manager.get_sessions()
        if s.source_app_user_model_id.casefold()
        in {"spotify.exe", "spotifyab.spotifymusic_zpdnekdrzrea0!spotify", "spotify"}
    ]
    if not sessions:
        return "Start a track in Spotify first."
    current = manager.get_current_session()
    session = next(
        (
            s
            for s in sessions
            if current and s.source_app_user_model_id == current.source_app_user_model_id
        ),
        sessions[0],
    )
    if action == "info":
        media = await session.try_get_media_properties_async()
        if not media or not media.title:
            return "Spotify hasn't shared the track title."
        artist = f" by {media.artist}" if media.artist else ""
        state = session.get_playback_info().playback_status.name.lower()
        return f"{media.title}{artist} ({state})."
    if action in {"next", "previous"}:
        skip = session.try_skip_next_async if action == "next" else session.try_skip_previous_async
        if await skip():
            return f"Requested the {action} track."
        return "Spotify declined that skip."
    playing = action == "play"
    desired = Status.PLAYING if playing else Status.PAUSED
    state = "playing" if playing else "paused"
    if session.get_playback_info().playback_status == desired:
        return f"Spotify is already {state}."
    accepted = await (session.try_play_async() if playing else session.try_pause_async())
    if not accepted:
        return f"Spotify declined the {action} command."
    for _ in range(12):
        if session.get_playback_info().playback_status == desired:
            return f"Spotify is {state}."
        await asyncio.sleep(0.075)
    return f"Sent {action} to Spotify. Playback hasn't updated yet."
