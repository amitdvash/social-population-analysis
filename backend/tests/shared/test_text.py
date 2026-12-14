import pytest

from src.shared.text import preprocess

# The table of docs/adr/emotions-module.md, decision 5, and the cases the script checks.
CASES = [
    ("so angry https://t.co/abc😡😡", "so angry http😡😡"),
    ("(see https://t.co/abc), wow!", "(see http), wow!"),
    ("really? https://t.co/abc?!", "really? http?!"),
    ("HTTPS://T.CO/ABC and WWW.Example.com", "http and http"),
    ("https://example.com/a?q=1&b=2#top", "http"),
    ("https://he.wikipedia.org/wiki/שלום", "http"),
    ("t.co/abc and example.com", "t.co/abc and example.com"),
    ("Awww...so cute", "Awww...so cute"),
    ("thanks @user_a!", "thanks @user!"),
    ("תודה ל@user_b", "תודה ל@user"),
    ("@user_aאיזה יופי", "@userאיזה יופי"),
    ("mail me@example.com", "mail me@example.com"),
    ("SO happy!!! 🎉 #grateful", "SO happy!!! 🎉 #grateful"),
]


@pytest.mark.parametrize(("text", "expected"), CASES)
def test_preprocess(text: str, expected: str) -> None:
    assert preprocess(text) == expected
