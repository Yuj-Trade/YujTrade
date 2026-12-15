import pytest

from app.telegram_paging import paginate_lines


def test_empty_input_returns_no_chunks():
    assert paginate_lines([]) == []


def test_one_line_one_chunk():
    assert paginate_lines(["hello"]) == ["hello"]


def test_chunk_ending_exactly_at_limit():
    lines = ["a" * 10, "b" * 10]
    assert paginate_lines(lines, limit=21) == ["aaaaaaaaaa\nbbbbbbbbbb"]


def test_multi_chunk_preserves_order_and_limit():
    lines = [f"line-{index}" for index in range(10)]
    chunks = paginate_lines(lines, limit=20)

    assert [line for chunk in chunks for line in chunk.split("\n")] == lines
    assert all(len(chunk) <= 20 for chunk in chunks)
    assert len(chunks) > 1


def test_oversize_line_raises():
    with pytest.raises(ValueError):
        paginate_lines(["x" * 11], limit=10)


def test_escaped_line_kept_whole():
    lines = [r"a\_b", "c"]
    chunks = paginate_lines(lines, limit=10)

    assert chunks == [r"a\_b" + "\n" + "c"]
    assert r"a\_b" in chunks[0]
