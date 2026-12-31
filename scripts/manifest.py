"""Manifest helpers: read/write the source-of-truth filename index.

The manifest lives at <repo>/manifest.jsonl. One JSON record per line, keyed by
filename. Each record tracks which devices (camera/local/external) currently
hold the file, the year-month bucket, byte size, and the last scan timestamp.

Format:
    {"name": "DJI_...MP4", "bucket": "2026-04", "size": 12345678,
     "camera": "DJI_013", "local": "2026-04", "external": null,
     "last_scanned": "2026-06-14T21:50:00"}
"""

from __future__ import annotations

import json
from typing import Literal, TypedDict

from common import REPO_ROOT

MANIFEST_PATH = REPO_ROOT / "manifest.jsonl"

Device = Literal["camera", "local", "external"]
DEVICES: tuple[Device, ...] = ("camera", "local", "external")


class Record(TypedDict):
    name: str
    bucket: str | None
    size: int | None
    camera: str | None  # subfolder on camera (e.g. "DJI_013") or None
    local: str | None  # bucket on local (e.g. "2026-04") or None
    external: str | None  # bucket on external or None
    last_scanned: str


def new_record(name: str) -> Record:
    return {
        "name": name,
        "bucket": None,
        "size": None,
        "camera": None,
        "local": None,
        "external": None,
        "last_scanned": "",
    }


def locations(record: Record) -> list[Device]:
    return [d for d in DEVICES if record[d]]


def load() -> dict[str, Record]:
    if not MANIFEST_PATH.exists():
        return {}
    records: dict[str, Record] = {}
    for line in MANIFEST_PATH.read_text().split("\n"):
        if line.strip():
            row = json.loads(line)
            record = new_record(row["name"])
            record.update(row)
            records[record["name"]] = record
    return records


def save(records: dict[str, Record]) -> None:
    tmp = MANIFEST_PATH.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(records[name]) + "\n" for name in sorted(records)))
    tmp.replace(MANIFEST_PATH)
