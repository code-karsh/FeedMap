import pytest

from pipeline.language import detect_script, tag_language


@pytest.mark.parametrize(
    "text,expected",
    [
        ("The app is very good and easy to use", "en"),
        ("Worst app", "en"),
        ("यह ऐप बहुत बेकार है", "hi_deva"),
        ("இந்த ஆப் நன்றாக இல்லை", "other_indic"),
        ("😡😡 111", "other"),
        ("app bahut bekar hai paise kat gaye", None),
        ("Delivery boy ne order cancel kar diya", None),
        ("xyzzy plugh", None),
    ],
)
def test_tag_language(text, expected):
    assert tag_language(text) == expected


def test_detect_script():
    assert detect_script("नमस्ते") == "deva"
    assert detect_script("hello") == "latin"
    assert detect_script("123 !!") == "none"
