from tests.support.runtime_guard import diff_snapshots, snapshot_tree


def test_snapshot_detects_new_modified_and_deleted_files(tmp_path):
    (tmp_path / "keep.txt").write_text("keep", encoding="utf-8")
    (tmp_path / "gone.txt").write_text("gone", encoding="utf-8")
    before = snapshot_tree(tmp_path)

    (tmp_path / "keep.txt").write_text("changed", encoding="utf-8")
    (tmp_path / "gone.txt").unlink()
    (tmp_path / "new.txt").write_text("new", encoding="utf-8")
    after = snapshot_tree(tmp_path)

    changes = diff_snapshots(before, after)
    assert changes == {
        "modified": ["keep.txt"],
        "added": ["new.txt"],
        "deleted": ["gone.txt"],
    }
