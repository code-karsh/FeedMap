from pipeline.themes import is_generic


def test_mostly_other_is_generic():
    assert is_generic(["other"] * 6 + ["service"] * 4)


def test_specific_theme_is_not_generic():
    assert not is_generic(["service"] * 8 + ["other"] * 2)


def test_half_other_is_not_generic_and_untyped_are_ignored():
    assert not is_generic(["other", "bug"])  # exactly half: not "most"
    assert is_generic(["other", "other", "bug", None, None])
    assert not is_generic([None, None])


def test_mostly_positive_theme_is_hidden():
    assert is_generic(["service"] * 4, ["positive"] * 3 + ["negative"])


def test_half_positive_or_untagged_sentiment_is_kept():
    assert not is_generic(["service"] * 2, ["positive", "negative"])
    assert not is_generic(["service"] * 2, [None, None])
