import os
import re
import sys
import unicodedata
from importlib.metadata import distribution
from pathlib import Path

import PIL.ImageFont
from PyInstaller.archive.readers import CArchiveReader

root = Path(__file__).resolve().parent
pkg = (root / "build/installer" if "--installer" in sys.argv else root / "dist") / "Dex"
profiles = [os.environ.get(k, "") for k in ("USERPROFILE", "USERNAME")]
markers = [
    s.lower().encode(enc)
    for x in profiles
    if len(x) > 4
    for s in (x, x.replace("\\", "/"))
    for enc in ("utf8", "utf-16le")
]
keys = re.compile(
    rb"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----|(?:sk-(?:proj-)?|gh[pousr]_|github_pat_|xox[baprs]-)[A-Za-z0-9_-]{30,}|AKIA[0-9A-Z]{16}"
)
issues = []


def scan(name, data):
    for match in keys.finditer(data):
        if name == "PIL.ImageFont":
            source = Path(PIL.ImageFont.__file__).read_bytes()
            if any(
                match[0] in block
                for block in re.findall(rb'b64decode\(b"""(.*?)"""', source, re.DOTALL)
            ):
                continue
        issues.append((name, "key pattern"))
    if name == "_internal/unicodedata.pyd" and data == Path(unicodedata.__file__).read_bytes():
        return
    if name.startswith("Licenses/"):
        for package in ("pillow", "pyinstaller"):
            if name.startswith(f"Licenses/{package}-"):
                dist = distribution(package)
                for entry in dist.files or ():
                    if entry.name.lower().startswith(("license", "copying")):
                        if Path(dist.locate_file(entry)).read_bytes() == data:
                            return
    data = data.lower()
    if name in {"numpy.__config__", "_internal/numpy-2.5.5.dist-info/DELVEWHEEL"}:
        wheel_build = b"c:/users/runneradmin/appdata/local/temp/cibw-run-4tkbs59h/"
        data = data.replace(wheel_build, b"").replace(wheel_build.replace(b"/", b"\\\\"), b"")
    if name == "numpy.__config__":
        data = data.replace(rb"c:\users\runneradmin\appdata\local\temp\build-env-sczvyqrc\scripts\python.exe", b"")
    if any(token in data for token in markers):
        issues.append((name, "local user marker"))


count = 0
for f in pkg.rglob("*"):
    if f.is_dir():
        continue
    count += 1
    name = f.relative_to(pkg).as_posix()
    if (
        f.suffix.lower()
        in {
            ".sqlite",
            ".sqlite3",
            ".db",
            ".log",
            ".key",
            ".pfx",
            ".env",
            ".wav",
            ".mp3",
            ".py",
            ".ps1",
            ".bak",
        }
        or f.name in ("hearing.json", "contacts.json", "reminders.json", "diagnostics.txt", ".env")
        or (f.name == "config.json" and name != "_internal/kokoro_onnx/config.json")
    ):
        issues.append((name, "unexpected file"))
    if not name.startswith("_internal/models/") or f.suffix in (
        ".json",
        ".txt",
        ".conf",
        ".exe",
        ".dll",
    ):
        scan(name, f.read_bytes())
archive = CArchiveReader(str(pkg / "Dex.exe"))
for name, entry in archive.toc.items():
    if entry[-1] == "z":
        pyz = archive.open_embedded_archive(name)
        for module in pyz.toc:
            scan(module, pyz.extract(module, raw=True) or b"")
    elif entry[-1] in ("s", "m", "M"):
        scan(name, archive.extract(name))
print("Files:", count, "Embedded modules:", len(pyz.toc), "Findings:", len(issues))
for issue in issues[:25]:
    print(*issue)
raise SystemExit(bool(issues))
