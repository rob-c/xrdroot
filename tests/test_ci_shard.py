from __future__ import annotations

from pathlib import Path

import pytest
from tools import ci_shard


def test_shards_partition_every_test_file_without_overlap(tmp_path: Path) -> None:
    tests_dir = tmp_path / "tests"
    sub = tests_dir / "nested"
    sub.mkdir(parents=True)
    (tests_dir / "test_alpha.py").write_text("x" * 100, encoding="utf-8")
    (tests_dir / "beta_test.py").write_text("x" * 400, encoding="utf-8")
    (tests_dir / "helper.py").write_text("x" * 900, encoding="utf-8")
    (sub / "test_gamma.py").write_text("x" * 250, encoding="utf-8")
    (sub / "test_delta.py").write_text("x" * 200, encoding="utf-8")

    files = ci_shard.discover_test_files(tmp_path)
    assert files == [
        "tests/beta_test.py",
        "tests/nested/test_delta.py",
        "tests/nested/test_gamma.py",
        "tests/test_alpha.py",
    ]
    buckets = ci_shard.assign_shards(tmp_path, files, 2)
    assert len(buckets) == 2
    assert sorted(path for bucket in buckets for path in bucket) == files
    assert set(buckets[0]).isdisjoint(buckets[1])
    assert buckets[0] == ["tests/beta_test.py", "tests/test_alpha.py"]
    assert buckets[1] == ["tests/nested/test_delta.py", "tests/nested/test_gamma.py"]


def test_shards_reject_non_positive_shard_count(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        ci_shard.assign_shards(tmp_path, [], 0)


def test_cli_prints_one_shard_and_rejects_out_of_range_index(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_one.py").write_text("pass\n", encoding="utf-8")
    (tests_dir / "test_two.py").write_text("pass\n", encoding="utf-8")

    code = ci_shard.main(["--root", str(tmp_path), "--shards", "2", "--index", "0"])
    assert code == 0
    assert capsys.readouterr().out.splitlines() == ["tests/test_one.py"]

    with pytest.raises(SystemExit):
        ci_shard.main(["--root", str(tmp_path), "--shards", "2", "--index", "2"])


def test_real_repository_shards_cover_every_test_file() -> None:
    root = Path(__file__).resolve().parents[1]
    files = ci_shard.discover_test_files(root)
    buckets = ci_shard.assign_shards(root, files, 5)
    flattened = [path for bucket in buckets for path in bucket]
    assert len(flattened) == len(set(flattened)) == len(files)
    assert all(buckets)
