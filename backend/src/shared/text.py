import re

# Bump when a change here alters any output; analyses store it in their provenance.
PREPROCESSING_VERSION = "1"

# A link runs over the characters a URL may hold, so an emoji ends it, and it ends in a letter,
# a digit or one of /=&#%+-, so punctuation that closes the sentence is not part of it.
_URL = re.compile(
    r"(?:https?://|(?<!\w)www\.)\w(?:[\w\-.~:/?#\[\]@!$&'()*+,;=%]*[\w/=&#%+-])?", re.IGNORECASE
)
# Names on X hold only these characters, so a Hebrew word touching one is kept. Before the @,
# they rule out a mention (an email address).
_MENTION = re.compile(r"(?<![A-Za-z0-9_])@[A-Za-z0-9_]+")


def preprocess(text: str) -> str:
    """Replace each link with `http` and each mention with `@user`; nothing else changes.

    Emoji, hashtags, punctuation and letter case carry the emotion, so they stay.
    """
    return _MENTION.sub("@user", _URL.sub("http", text))


def count_words(text: str) -> int:
    """Return how many words the author wrote: not links, mentions, emoji or punctuation."""
    written = _MENTION.sub(" ", _URL.sub(" ", text))
    return sum(any(map(str.isalnum, word)) for word in written.split())
