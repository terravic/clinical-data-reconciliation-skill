"""
Version-Controlled Rules Matrix (Module D).
Tracks active and historical scoring rules by month, plan, and version
to guarantee auditability and reproducible calculations.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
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

    def __init__(self, storage_path: Optional[str] = None):
        self.storage_path = Path(storage_path) if storage_path else None
        self.entries: List[VersionMatrixEntry] = []
        if self.storage_path and self.storage_path.exists():
            self.load()

    def register_entry(self, entry: VersionMatrixEntry) -> None:
        """Adds or updates an entry for a given plan and transaction month."""
        self.entries = [
            e for e in self.entries
            if not (e.plan_id == entry.plan_id and e.transaction_month == entry.transaction_month)
        ]
        self.entries.append(entry)
        if self.storage_path:
            self.save()

    def get_entry(self, plan_id: str, transaction_month: str) -> Optional[VersionMatrixEntry]:
        """Retrieves exact rubric specification active during a past transaction month."""
        for e in self.entries:
            if e.plan_id == plan_id and e.transaction_month == transaction_month:
                return e
        return None

    def list_entries(self, plan_id: Optional[str] = None) -> List[VersionMatrixEntry]:
        if plan_id:
            return [e for e in self.entries if e.plan_id == plan_id]
        return list(self.entries)

    def save(self) -> None:
        if not self.storage_path:
            return
        data = [asdict(e) for e in self.entries]
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        if self.storage_path.suffix.lower() in (".yaml", ".yml"):
            self.storage_path.write_text(yaml.safe_dump(data), encoding="utf-8")
        else:
            self.storage_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def load(self) -> None:
        if not self.storage_path or not self.storage_path.exists():
            return
        content = self.storage_path.read_text(encoding="utf-8-sig")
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
