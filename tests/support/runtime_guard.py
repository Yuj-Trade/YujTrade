from pathlib import Path


def snapshot_tree(root):
    root = Path(root)
    snapshot = {}
    if not root.exists():
        return snapshot
    for path in root.rglob("*"):
        if path.is_file():
            stat = path.stat()
            snapshot[path.relative_to(root).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return snapshot


def diff_snapshots(before, after):
    return {
        "modified": sorted(
            name for name in before.keys() & after.keys() if before[name] != after[name]
        ),
        "added": sorted(after.keys() - before.keys()),
        "deleted": sorted(before.keys() - after.keys()),
    }
