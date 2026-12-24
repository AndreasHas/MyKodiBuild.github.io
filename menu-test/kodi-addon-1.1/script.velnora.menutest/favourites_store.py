"""Private, local favourite lists; nothing here contacts a provider or a server."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

GROUPS = (
    ("albanian-tv", "Albanian channels"),
    ("greek-tv", "Greek channels"),
    ("movies", "Movies"),
    ("series", "Series"),
    ("kids", "Kids movies"),
)
GROUP_LABELS = dict(GROUPS)
SELF = "script.velnora.menutest"


def is_supported_path(path):
    if not isinstance(path, str) or not path.strip() or path.strip() in (".", "..") or "\x00" in path:
        return False
    if path.lower().startswith("plugin://" + SELF + "/"):
        return False
    # Keep Kodi's existing paths, not arbitrary builtin commands.
    if path.lower().startswith(("plugin://", "pvr://", "videodb://", "musicdb://", "library://",
                                "special://", "http://", "https://", "file://", "smb://", "nfs://")):
        return True
    return os.path.isabs(path) or (len(path) > 2 and path[1] == ":" and path[2] in ("\\", "/"))


def record(label, path, is_folder=False, art=None):
    if not is_supported_path(path):
        raise ValueError("This item does not expose a playable or browsable Kodi path.")
    label = str(label or "").strip()
    if not label or label == "..":
        raise ValueError("This item cannot be saved.")
    is_folder = bool(is_folder)
    ident = hashlib.sha256((str(is_folder) + "\n" + path).encode("utf-8")).hexdigest()
    safe_art = {k: v for k, v in (art or {}).items() if k in ("thumb", "icon", "fanart") and isinstance(v, str) and v}
    return {"id": ident, "label": label, "path": path, "folder": is_folder, "art": safe_art}


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def read(self):
        if not self.path.exists():
            return {key: [] for key in GROUP_LABELS}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("The favourites file could not be read.")
        for group in GROUP_LABELS:
            if group not in data:
                data[group] = []
            if not isinstance(data[group], list):
                raise ValueError("The favourites file could not be read.")
        return data

    def write(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".favourites-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, str(self.path))
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def add(self, group, item):
        if group not in GROUP_LABELS:
            raise ValueError("Unknown favourites list.")
        data = self.read()
        if any(x.get("id") == item["id"] for x in data[group]):
            return False
        data[group].append(item)
        self.write(data)
        return True

    def remove(self, group, ident):
        data = self.read()
        original = data[group]
        data[group] = [x for x in original if x.get("id") != ident]
        if len(data[group]) == len(original):
            return False
        self.write(data)
        return True

    def move(self, group, ident, target):
        if group == target:
            return False
        data = self.read()
        item = next((x for x in data[group] if x.get("id") == ident), None)
        if item is None:
            return False
        if not any(x.get("id") == ident for x in data[target]):
            data[target].append(item)
        data[group] = [x for x in data[group] if x.get("id") != ident]
        self.write(data)
        return True
