import os
from pathlib import Path

DATA = Path(os.environ["LOCALAPPDATA"]) / "DexAssistant"
DATA.mkdir(parents=True, exist_ok=True)
