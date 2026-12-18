import pytest

from scripts.evaluate import parse_label, score


def test_labels():
    assert parse_label("0;2", 3) == {0, 2}
    assert parse_label(" None ", 3) == set()
    for bad in ("", "7", "x"):
        with pytest.raises(ValueError):
            parse_label(bad, 3)


def test_score():
    result = score([{0, 1}, set()], [{0}, set()])
    assert result == {"exact": 0.5, "precision": 0.5, "recall": 1.0}
