"""The work folder: inbox/, plans/, processed/, failed/, logs/. Refuses paths outside it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SUBDIRS = ("inbox", "plans", "processed", "failed", "logs")


class WorkdirError(Exception):
    """Bad file name or missing file. Message is safe to show."""


@dataclass(frozen=True)
class InboxEntry:
    name: str
    size_bytes: int
    modified: str  # ISO 8601, UTC


class Workdir:
    def __init__(self, root: Path):
        self.root = Path(root)

    def ensure(self) -> None:
        for sub in SUBDIRS:
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    @property
    def inbox(self) -> Path:
        return self.root / "inbox"

    @property
    def plans(self) -> Path:
        return self.root / "plans"

    @property
    def processed(self) -> Path:
        return self.root / "processed"

    @property
    def failed(self) -> Path:
        return self.root / "failed"

    @property
    def audit_log(self) -> Path:
        return self.root / "logs" / "audit.jsonl"

    def inbox_file(self, name: str) -> Path:
        """Resolve a bare file name inside inbox/. Rejects paths, '..' and missing files."""
        if not name or name in (".", "..") or Path(name).name != name or "/" in name or "\\" in name:
            raise WorkdirError(f"Give just a file name from the inbox (for example sis_export.csv), not a path: {name!r}")
        path = (self.inbox / name).resolve()
        if path.parent != self.inbox.resolve():
            raise WorkdirError(f"{name!r} is not inside the inbox folder")
        if not path.is_file():
            raise WorkdirError(f"{name!r} is not in the inbox. Call list_inbox to see the files that are there.")
        return path

    def list_inbox(self) -> list[InboxEntry]:
        if not self.inbox.exists():
            return []
        entries = []
        for p in sorted(self.inbox.iterdir()):
            if p.is_file() and not p.name.startswith("."):
                st = p.stat()
                modified = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
                entries.append(InboxEntry(p.name, st.st_size, modified))
        return entries
