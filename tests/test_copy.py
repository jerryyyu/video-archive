"""Footage must never be overwritten, and never be left behind without a word.

Run: python -m unittest discover tests
"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from collections.abc import Iterable
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pull
import push
from common import Config, Transfer, copy_files


def nothing_known(_roots: Iterable[Path], _cfg: Config) -> set[str]:
    return set()


class CopyTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def clip(self, path: str, data: bytes) -> Path:
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def copy(self, *transfers: Transfer) -> tuple[object, str]:
        """The exit code, or None, and what was said about problems."""
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            try:
                copy_files(list(transfers), "copied", apply=True)
            except SystemExit as e:
                return e.code, err.getvalue()
        return None, err.getvalue()

    def test_different_footage_at_the_destination_is_reported_and_kept(self) -> None:
        new, old = self.clip("a/Clip.mp4", b"new!"), self.clip("b/clip.mp4", b"old!")
        other = self.clip("a/other.mp4", b"other")
        code, said = self.copy(Transfer(new, old), Transfer(other, self.root / "b/other.mp4"))
        self.assertEqual(code, 1)
        self.assertIn(str(new), said)
        self.assertIn(str(old), said)
        self.assertEqual(old.read_bytes(), b"old!")
        # The rest is still copied.
        self.assertEqual((self.root / "b/other.mp4").read_bytes(), b"other")

    def test_same_footage_at_the_destination_is_fine(self) -> None:
        src, dest = self.clip("a/Clip.mp4", b"same"), self.clip("b/clip.mp4", b"same")
        self.assertEqual(self.copy(Transfer(src, dest)), (None, ""))

    def test_a_destination_that_cannot_be_compared_is_reported(self) -> None:
        src, dest = self.clip("a/Clip.mp4", b"x"), self.root / "b/clip.mp4"
        dest.mkdir(parents=True)
        self.assertEqual(self.copy(Transfer(src, dest))[0], 1)
        same = self.clip("c/clip.mp4", b"x")
        with patch("common.filecmp.cmp", side_effect=PermissionError):
            self.assertEqual(self.copy(Transfer(src, same))[0], 1)

    def test_push_and_pull_fail_every_time_until_it_is_resolved(self) -> None:
        local, external = self.root / "local", self.root / "drive/archive"
        self.clip("local/2026-01/Clip.mp4", b"mine")
        self.clip("drive/archive/2026-01/Clip.mp4", b"theirs")
        cfg = Config(local, local, (local,), external, None, (), (), frozenset())
        for script in (push, pull):
            args = [script.__name__, "--apply", "--bucket", "2026-01"]
            # On a case-insensitive drive, Clip and clip are one path, which the plan misses.
            with (
                patch.object(script, "load_config", return_value=cfg),
                patch.object(script, "names_under", side_effect=nothing_known),
                patch.object(sys, "argv", args),
            ):
                for _ in range(2):
                    err = io.StringIO()
                    with redirect_stdout(io.StringIO()), redirect_stderr(err):
                        self.assertRaises(SystemExit, script.main)
                    self.assertIn("NOT COPIED", err.getvalue())
        self.assertEqual((local / "2026-01/Clip.mp4").read_bytes(), b"mine")
        self.assertEqual((external / "2026-01/Clip.mp4").read_bytes(), b"theirs")


if __name__ == "__main__":
    unittest.main()
