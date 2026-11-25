from harnessbridge.text import collapse_title_text, truncate_title


def test_collapse_title_text_normalizes_whitespace() -> None:
    assert collapse_title_text("  fix\n  flaky tests  ") == "fix flaky tests"
    assert collapse_title_text(" \t\n ") is None
    assert collapse_title_text(None) is None


def test_truncate_title_returns_stripped_text_when_within_limit() -> None:
    assert truncate_title("  fix tests  ", limit=20) == "fix tests"


def test_truncate_title_adds_ellipsis_when_over_limit() -> None:
    assert truncate_title("abcdefgh", limit=5) == "ab..."
