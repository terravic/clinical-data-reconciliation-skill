"""
Version-Controlled Rules Matrix (Module D).
Tracks active and historical scoring rules by month, plan, and version
to guarantee auditability and reproducible calculations.
"""

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
import yaml


@dataclass
class VersionMatrixEntry:
    plan_id: str
    plan_name: str
    transaction_month: str  # YYYY-MM
    rubric_id: str
    rubric_version: str
    uscdi_version: str
    gold_view_name: str
    overall_pass_threshold: float
    effective_start: str
    effective_end: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class VersionMatrixManager:
    """Manages versioned matrix mapping transaction periods to active rubrics."""

    def __init__(self, storage_path: Optional[Union[str, Path]] = None):
        if storage_path is not None:
            if not str(storage_path).strip():
                raise ValueError("storage_path must not be empty")
            self.storage_path: Optional[Path] = Path(storage_path)
        else:
            self.storage_path = None
        self._entries_by_key: Dict[Tuple[str, str], VersionMatrixEntry] = {}
        if self.storage_path is not None:
            self.load()

    @property
    def entries(self) -> List[VersionMatrixEntry]:
        return list(self._entries_by_key.values())

    @entries.setter
    def entries(self, items: List[VersionMatrixEntry]) -> None:
        self._entries_by_key = {(e.plan_id, e.transaction_month): e for e in items}

    def register_entry(self, entry: VersionMatrixEntry) -> None:
        """Adds or updates an entry for a given plan and transaction month."""
        key = (entry.plan_id, entry.transaction_month)
        previous_state = dict(self._entries_by_key)
        # Pop before re-inserting so updated entries move to the end (matching list append order).
        self._entries_by_key.pop(key, None)
        self._entries_by_key[key] = entry
        if self.storage_path is not None:
            try:
                self.save()
            except Exception:
                self._entries_by_key = previous_state
                raise

    def get_entry(self, plan_id: str, transaction_month: str) -> Optional[VersionMatrixEntry]:
        """Retrieves exact rubric specification active during a past transaction month."""
        return self._entries_by_key.get((plan_id, transaction_month))

    def list_entries(self, plan_id: Optional[str] = None) -> List[VersionMatrixEntry]:
        if plan_id is not None:
            return [e for e in self._entries_by_key.values() if e.plan_id == plan_id]
        return list(self._entries_by_key.values())

    def save(self) -> None:
        if self.storage_path is None:
            return
        data = [asdict(e) for e in self._entries_by_key.values()]
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        if self.storage_path.suffix.lower() in (".yaml", ".yml"):
            serialized = yaml.safe_dump(data)
        else:
            serialized = json.dumps(data, indent=2)

        # Write to a closed sibling temp file before os.replace for atomic, Windows-safe updates.
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.storage_path.parent),
            prefix=f".{self.storage_path.name}.",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                tmp_file.write(serialized)
            os.replace(tmp_path, self.storage_path)
        except Exception:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def load(self) -> None:
        if self.storage_path is None:
            return
        try:
            content = self.storage_path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            self._entries_by_key = {}
            return
        if self.storage_path.suffix.lower() in (".yaml", ".yml"):
            raw = yaml.safe_load(content)
        else:
            raw = json.loads(content)

        if raw is None:
            raw = []
        if not isinstance(raw, list):
            raise ValueError(
                f"Expected a list of version matrix entries in {self.storage_path}, got {type(raw).__name__}"
            )

        entries: List[VersionMatrixEntry] = []
        for idx, item in enumerate(raw, 1):
            if not isinstance(item, dict):
                raise ValueError(
                    f"Expected mapping for version matrix entry #{idx} in {self.storage_path}, got {type(item).__name__}"
                )
            try:
                entries.append(VersionMatrixEntry(**item))
            except TypeError as exc:
                raise ValueError(
                    f"Invalid version matrix entry #{idx} in {self.storage_path}: {exc}"
                ) from exc
        self.entries = entries
