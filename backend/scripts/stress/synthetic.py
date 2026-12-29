"""Writes a synthetic dataset in the layout that ingestion gives an uploaded one.

Nothing here comes from a real post. The first posts of a large dataset are the same as those of
a smaller one, so the scores of two runs can be compared where they overlap.
"""

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

POSTS_PER_AUTHOR = 64
SEED = 20261229
FIRST_POST_AT = datetime(2026, 1, 1, tzinfo=UTC)

SENTENCES = {
    "en": [
        "The bus was late again and I missed the first half of the lecture.",
        "I finally finished the book my sister gave me, and I loved the ending!",
        "Does anyone know a quiet place to study near the library?",
        "Honestly I am worried about next month, the bills keep growing.",
        "We walked along the beach until sunset and talked about everything 🌅",
        "This update broke the only feature I used every day. Great job 🙄",
        "Thank you @example_user for the help yesterday https://example.com/talk",
        "I planned the whole week in advance and it already fell apart.",
        "My neighbours are having a party and I would rather sleep.",
        "So proud of my team today, nobody believed we could do it 💪",
    ],
    "he": [
        "האוטובוס שוב איחר ופספסתי חצי מההרצאה.",
        "סוף סוף סיימתי את הספר שאחותי הביאה לי, איזה סוף יפה!",
        "מישהו מכיר מקום שקט ללמוד בו ליד הספרייה?",
        "האמת שאני מודאג מהחודש הבא, החשבונות רק גדלים.",
        "הלכנו לאורך החוף עד השקיעה ודיברנו על הכול 🌅",
        "העדכון הזה הרס את הדבר היחיד שהשתמשתי בו כל יום. כל הכבוד 🙄",
        "תודה @example_user על העזרה אתמול https://example.com/talk",
        "תכננתי את כל השבוע מראש והכול כבר התפרק.",
        "לשכנים יש מסיבה ואני רק רוצה לישון.",
        "כל כך גאה בצוות שלי היום, אף אחד לא האמין שנצליח 💪",
    ],
}


def write_dataset(folder: Path, posts: int) -> None:
    """Write authors.parquet and posts.parquet with this many posts, in post_seq order."""
    rng = random.Random(SEED)
    rows = [_post(rng, post_seq) for post_seq in range(posts)]
    folder.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), folder / "posts.parquet")
    authors = range(rows[-1]["author_seq"] + 1)
    pq.write_table(
        pa.table(
            {
                "author_seq": list(authors),
                "author_id": [f"author-{seq}" for seq in authors],
                "population": ["even" if seq % 2 == 0 else "odd" for seq in authors],
            }
        ),
        folder / "authors.parquet",
    )


def _post(rng: random.Random, post_seq: int) -> dict[str, object]:
    author_seq = post_seq // POSTS_PER_AUTHOR
    # An author writes in one language, as most do.
    language = "he" if author_seq % 2 else "en"
    return {
        "post_seq": post_seq,
        "post_id": f"post-{post_seq}",
        "author_id": f"author-{author_seq}",
        "author_seq": author_seq,
        "text": " ".join(rng.choices(SENTENCES[language], k=rng.randint(1, 4))),
        "created_at": FIRST_POST_AT + timedelta(minutes=post_seq),
        "lang": language,
        "metadata": None,
    }
