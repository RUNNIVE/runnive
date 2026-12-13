# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Overlapping folder moves must reject before changing either tree."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from tests.test_file_op import _engine, _run


def test_sibling_folders_with_shared_name_prefix_can_be_copied_and_moved():
    with TemporaryDirectory(prefix="ornel_overlap_") as folder:
        root = Path(folder)
        source = root / "source"
        source.mkdir()
        (source / "payload.txt").write_text("original", encoding="utf-8")
        engine = _engine()
        copied = root / "source-copy"
        _run(engine, op="copy", path=str(source), dest=str(copied))
        assert (copied / "payload.txt").read_text(encoding="utf-8") == "original"
        moved = root / "source-moved"
        _run(engine, op="move", path=str(source), dest=str(moved))
        assert (moved / "payload.txt").read_text(encoding="utf-8") == "original"
        assert not source.exists()


def test_copy_into_descendant_does_not_recursively_copy_itself():
    with TemporaryDirectory(prefix="ornel_overlap_") as folder:
        source = Path(folder) / "source"
        source.mkdir()
        (source / "payload.txt").write_text("original", encoding="utf-8")
        (source / "new").mkdir()
        engine = _engine()
        limit = sys.getrecursionlimit()
        try:
            # Bound the broken copytree recursion during reproduction.
            sys.setrecursionlimit(150)
            _run(engine, op="copy", path=str(source),
                 dest=str(source / "new"), overwrite=True)
        finally:
            sys.setrecursionlimit(limit)
        assert not (source / "new" / "source").exists(), "Copy recursively copied its own output"


def test_move_over_ancestor_preserves_source_and_other_files():
    with TemporaryDirectory(prefix="ornel_overlap_") as folder:
        root = Path(folder)
        source = root / "item" / "nested" / "item"
        source.mkdir(parents=True)
        payload = source / "payload.txt"
        payload.write_text("original", encoding="utf-8")
        sibling = root / "item" / "keep.txt"
        sibling.write_text("keep", encoding="utf-8")
        engine = _engine()
        _run(engine, op="move", path=str(source), dest=str(root), overwrite=True)
        assert payload.exists(), "Overwriting an ancestor deleted the source"
        assert payload.read_text(encoding="utf-8") == "original"
        assert sibling.read_text(encoding="utf-8") == "keep"


def test_move_into_descendant_does_not_create_partial_directories():
    with TemporaryDirectory(prefix="ornel_overlap_") as folder:
        source = Path(folder) / "source"
        source.mkdir()
        (source / "payload.txt").write_text("original", encoding="utf-8")
        engine = _engine()
        _run(engine, op="move", path=str(source),
             dest=str(source / "new" / "destination"), overwrite=True)
        assert not (source / "new").exists(), "Rejected move left a partial target tree"
        assert (source / "payload.txt").read_text(encoding="utf-8") == "original"
