#!/usr/bin/env python3
"""Replace files in a dumped tree with the donor device's copies.

A version's definitions may name a donor under android.donor: a second device
whose build of certain files is the one worth shipping. The donor's files
matching each glob replace the main tree's, so everything downstream sees one
tree.
"""

import argparse
import shutil
import sys
from pathlib import Path

import yaml

from build_manifest import walk_tree
from globmatch import matches


def donor_of(defs_path: Path) -> dict:
    """The android.donor block of a definition file, or {} if it has none."""
    try:
        doc = yaml.safe_load(defs_path.read_text())
    except (OSError, yaml.YAMLError):
        return {}
    donor = ((doc or {}).get("android") or {}).get("donor") or {}
    if not donor.get("device") or not donor.get("files"):
        return {}
    return donor


def partitions_of(globs: list[str]) -> list[str]:
    """The partitions a donor's globs reach into, which is all that needs extracting."""
    return sorted({g.split("/", 1)[0] for g in globs})


def graft(tree: Path, donor_tree: Path, globs: list[str]) -> tuple[list[str], list[str]]:
    """Swap in the donor's files. Returns (removed, added), tree-relative.

    Raises LookupError for a glob the donor has nothing for: shipping the main
    device's copy in its place is the failure a donor exists to prevent.
    """
    ours = walk_tree(tree)
    theirs = walk_tree(donor_tree)
    removed: list[str] = []
    added: list[str] = []
    for glob in globs:
        incoming = [f for f in theirs if matches(glob, f)]
        if not incoming:
            raise LookupError(f"donor has no file matching {glob}")
        for rel in (f for f in ours if matches(glob, f)):
            (tree / rel).unlink()
            removed.append(rel)
        for rel in incoming:
            dest = tree / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(donor_tree / rel, dest, follow_symlinks=False)
            added.append(rel)
    return removed, added


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--packages", required=True, help="package definition yaml")
    p.add_argument("--tree", required=True, help="main device's extracted tree")
    p.add_argument("--donor-tree", required=True, help="donor device's extracted tree")
    args = p.parse_args()

    donor = donor_of(Path(args.packages))
    if not donor:
        print(f"{args.packages} names no donor; nothing to graft")
        return 0
    try:
        removed, added = graft(Path(args.tree), Path(args.donor_tree), donor["files"])
    except LookupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    for rel in removed:
        print(f"  - {rel}")
    for rel in added:
        print(f"  + {rel} (from {donor['device']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
