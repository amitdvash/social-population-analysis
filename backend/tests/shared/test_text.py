import pytest

from src.shared.text import count_words, preprocess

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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("@user_a @user_b https://t.co/abc", 0),
        ("look (https://t.co/abc)!", 1),
        ("so angry 😡 !!!", 2),
        ("don't mail me@example.com", 3),
        ('תודה @user_b, צה"ל ניצח #גאווה', 4),
        ("", 0),
    ],
)
def test_count_words_counts_only_what_the_author_wrote(text: str, expected: int) -> None:
    assert count_words(text) == expected
