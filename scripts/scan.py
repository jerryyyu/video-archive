"""Scan camera/local/external and update the manifest source of truth.

Each device's presence is set to its containing folder (e.g. "DJI_013" on the
camera, "2026-04" on local/external) or None if missing. Records for files no
longer present anywhere are dropped.

Usage:
    python scripts/scan.py                # scan all available devices
    python scripts/scan.py --camera-only  # only update camera column
    python scripts/scan.py --local-only
    python scripts/scan.py --external-only
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import manifest
from common import CAPCUT, Config, iter_files, load_config, year_month_bucket

# {filename: (presence marker, size in bytes)}
Found = dict[str, tuple[str, int]]


def scan_root(root: Path, cfg: Config, marker: str | None = None) -> Found:
    """Find files under root, marking each with `marker` or its top-level folder."""
    return {
        p.name: (marker or p.relative_to(root).parts[0], p.stat().st_size)
        for p in iter_files(root, cfg)
    }


def scan_camera(cfg: Config) -> Found | None:
    dcim = cfg.camera_mount / "DCIM"
    if not dcim.exists():
        print(f"camera: not mounted at {cfg.camera_mount} (skipped — existing entries preserved)")
        return None
    found = scan_root(dcim, cfg)
    print(f"camera: {len(found)} files")
    return found


def scan_local(cfg: Config) -> Found | None:
    roots = [r for r in cfg.local_scan_roots if r.exists()]
    # CapCut subfolders are project names rather than buckets.
    capcut = scan_root(cfg.capcut_exports, cfg, marker=CAPCUT) if cfg.capcut_exports else {}
    if not roots and not capcut:
        print("local: no roots exist (skipped)")
        return None
    found: Found = {}
    for root in reversed(roots):  # earlier roots win, CapCut over all
        found.update(scan_root(root, cfg))
    found.update(capcut)
    suffix = f" + {len(capcut)} capcut exports" if capcut else ""
    print(f"local: {len(found)} files across {len(roots)} root(s){suffix}")
    return found


def scan_external(cfg: Config) -> Found | None:
    if not cfg.external_archive or not cfg.external_archive.exists():
        print("external: not mounted (skipped — existing entries preserved)")
        return None
    found = scan_root(cfg.external_archive, cfg)
    print(f"external: {len(found)} files")
    return found


SCANNERS = {"camera": scan_camera, "local": scan_local, "external": scan_external}


def update_device(
    records: dict[str, manifest.Record], device: manifest.Device, found: Found
) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    # Clear this device on every record first so removals are reflected.
    for r in records.values():
        r[device] = None
    for name, (marker, size) in found.items():
        r = records.setdefault(name, manifest.new_record(name))
        fallback = CAPCUT if marker == CAPCUT else None
        r["bucket"] = r["bucket"] or year_month_bucket(name) or fallback
        r["size"] = size
        r[device] = marker
        r["last_scanned"] = now


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    for device in manifest.DEVICES:
        ap.add_argument(f"--{device}-only", action="append_const", const=device, dest="devices")
    selected = ap.parse_args().devices or manifest.DEVICES

    cfg = load_config()
    records = manifest.load()
    for device in manifest.DEVICES:
        found = SCANNERS[device](cfg) if device in selected else None
        if found is not None:
            update_device(records, device, found)

    kept = {name: r for name, r in records.items() if manifest.locations(r)}
    if len(kept) < len(records):
        print(f"dropped {len(records) - len(kept)} stale entries")
    manifest.save(kept)
    print(f"manifest now tracks {len(kept)} files at {manifest.MANIFEST_PATH}")


if __name__ == "__main__":
    main()
