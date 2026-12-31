"""Query the manifest: show where files live across camera/computer/external.

Usage:
    python scripts/status.py                       # high-level summary
    python scripts/status.py --bucket 2026-04      # files in this YYYY-MM bucket
    python scripts/status.py --missing-from local  # not present on local
    python scripts/status.py --only-on camera      # only on camera (not yet ingested)
"""

from __future__ import annotations

import argparse
from collections import Counter

import manifest
from common import UNSORTED, format_gb
from manifest import DEVICES, Record


def print_summary(records: list[Record]) -> None:
    totals = Counter(r["bucket"] or UNSORTED for r in records)
    present = Counter((r["bucket"] or UNSORTED, d) for r in records for d in manifest.locations(r))
    everywhere = sum(len(manifest.locations(r)) == len(DEVICES) for r in records)

    print(f"{len(records)} tracked files")
    print(f"  fully synced (camera+local+external): {everywhere}")
    print()
    print(f"{'bucket':<12} {'total':>6} {'camera':>7} {'local':>6} {'external':>9}")
    for b, total in sorted(totals.items()):
        camera, local, external = (present[b, d] for d in DEVICES)
        print(f"{b:<12} {total:>6} {camera:>7} {local:>6} {external:>9}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bucket", help="filter to a YYYY-MM bucket")
    ap.add_argument("--missing-from", choices=DEVICES, help="show files not on this device")
    ap.add_argument("--only-on", choices=DEVICES, help="show files only on this device")
    ap.add_argument("--limit", type=int, default=20, help="max files to list (default 20)")
    args = ap.parse_args()

    records = list(manifest.load().values())
    if not records:
        print("manifest is empty — run scripts/scan.py first")
        return
    if not (args.bucket or args.missing_from or args.only_on):
        print_summary(records)
        return

    matches = [
        r
        for r in records
        if (not args.bucket or r["bucket"] == args.bucket)
        and args.missing_from not in manifest.locations(r)
        and (not args.only_on or manifest.locations(r) == [args.only_on])
    ]
    print(f"{len(matches)} file(s), {format_gb(sum(r['size'] or 0 for r in matches))}")
    for r in sorted(matches, key=lambda r: r["name"])[: args.limit]:
        print(f"  {r['name']}  [{','.join(manifest.locations(r)) or '-'}]")
    if len(matches) > args.limit:
        print(f"  ... ({len(matches) - args.limit} more)")


if __name__ == "__main__":
    main()
