import os
from pathlib import Path


def snapshot_tree(root):
    root = Path(root)
    snapshot = {}
    if not root.exists():
        return snapshot
    stack = [root]
    while stack:
        current = stack.pop()
        with os.scandir(current) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    stack.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    stat = entry.stat(follow_symlinks=False)
                    snapshot[Path(entry.path).relative_to(root).as_posix()] = (
                        stat.st_size,
                        stat.st_mtime_ns,
                    )
    return snapshot


def diff_snapshots(before, after):
    return {
        "modified": sorted(
            name for name in before.keys() & after.keys() if before[name] != after[name]
        ),
        "added": sorted(after.keys() - before.keys()),
        "deleted": sorted(before.keys() - after.keys()),
    }
