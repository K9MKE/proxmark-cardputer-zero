"""Persistent tag database — the user's saved cards ('slots')."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Iterable, Optional

from ..pm3.models import Tag


class TagDB:
    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)
        self.tags: list[Tag] = []
        self.load()

    def load(self) -> None:
        self.tags = []
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text())
                self.tags = [Tag.from_dict(d) for d in data.get("tags", [])]
            except (json.JSONDecodeError, OSError):
                self.tags = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "tags": [t.to_dict() for t in self.tags]}
        # Atomic write so a yank of power mid-save can't corrupt the DB.
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(payload, f, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    # CRUD -----------------------------------------------------------------
    def add(self, tag: Tag) -> Tag:
        self.tags.insert(0, tag)
        self.save()
        return tag

    def remove(self, tag_id: str) -> bool:
        before = len(self.tags)
        self.tags = [t for t in self.tags if t.id != tag_id]
        if len(self.tags) != before:
            self.save()
            return True
        return False

    def get(self, tag_id: str) -> Optional[Tag]:
        return next((t for t in self.tags if t.id == tag_id), None)

    def update(self, tag: Tag) -> None:
        for i, t in enumerate(self.tags):
            if t.id == tag.id:
                self.tags[i] = tag
                break
        self.save()

    def toggle_favorite(self, tag_id: str) -> None:
        t = self.get(tag_id)
        if t:
            t.favorite = not t.favorite
            self.save()

    # Import / export ------------------------------------------------------
    def export_to(self, path: str | os.PathLike, ids: Optional[Iterable[str]] = None) -> int:
        sel = self.tags if ids is None else [t for t in self.tags if t.id in set(ids)]
        payload = {"version": 1, "tags": [t.to_dict() for t in sel]}
        Path(path).write_text(json.dumps(payload, indent=2))
        return len(sel)

    def import_from(self, path: str | os.PathLike) -> int:
        data = json.loads(Path(path).read_text())
        incoming = [Tag.from_dict(d) for d in data.get("tags", [])]
        existing = {t.id for t in self.tags}
        added = 0
        for t in incoming:
            if t.id in existing:
                t.id = t.id + "x"  # avoid clobber
            self.tags.insert(0, t)
            added += 1
        self.save()
        return added

    def __len__(self) -> int:
        return len(self.tags)
