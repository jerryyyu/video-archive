"""Push local archive -> external drive.

Covers the DJI local roots (into YYYY-MM buckets) and CapCut exports
(into <external>/capcut/, preserving the per-project folder layout).

Usage:
    python scripts/push.py                   # dry-run preview
    python scripts/push.py --apply           # actually copy
    python scripts/push.py --apply --bucket 2026-04   # only one year-month
    python scripts/push.py --apply --bucket capcut    # only CapCut exports
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common import (
    CAPCUT,
    Config,
    Transfer,
    copy_files,
    iter_files,
    load_config,
    names_under,
    print_total,
    require_external,
)


def plan(cfg: Config, bucket: str | None) -> list[Transfer]:
    external = require_external(cfg, hint=" — set it once the drive is plugged in")
    if not external.parent.exists():
        sys.exit(f"external archive parent does not exist: {external.parent}")

    # Each source root, with the folder it maps to on the external drive.
    sources = [(root, Path()) for root in cfg.local_scan_roots]
    if cfg.capcut_exports:
        sources.append((cfg.capcut_exports, Path(CAPCUT)))

    seen = names_under((external,), cfg)
    transfers: list[Transfer] = []
    for root, folder in sources:
        for src in iter_files(root, cfg):
            rel = folder / src.relative_to(root)
            if src.name in seen or (bucket and not str(rel).startswith(f"{bucket}/")):
                continue
            transfers.append(Transfer(src, external / rel))
            seen.add(src.name)
    return transfers


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="actually copy files")
    ap.add_argument("--bucket", help="only this YYYY-MM bucket (or any top-level dir)")
    args = ap.parse_args()

    transfers = plan(load_config(), args.bucket)
    print_total(transfers, "push")
    copy_files(transfers, "pushed", apply=args.apply)


if __name__ == "__main__":
    main()
