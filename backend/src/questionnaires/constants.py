from enum import StrEnum

import pyarrow as pa

# author_v3 is Listing 1 of arXiv:2611.16586, with the questionnaire's own scale in place
# of the paper's and a rule against instructions hidden in posts.
PROMPT_VERSION = "author_v3"
# How the prompt tells the LLM to answer when the posts are not enough.
NO_ANSWER = "NA"


class AnswerStatus(StrEnum):
    """Why an item has a score, or has none."""

    ANSWERED = "answered"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    NO_USABLE_POSTS = "no_usable_posts"
    INVALID_RESPONSE = "invalid_response"


# One row per author and item, so questionnaires of every length share one schema.
RESULT_SCHEMA = pa.schema(
    [
        pa.field("author_id", pa.string(), nullable=False),
        pa.field("item_id", pa.string(), nullable=False),
        pa.field("status", pa.string(), nullable=False),
        # As answered, before reverse scoring; null unless status is "answered".
        pa.field("score", pa.int8()),
    ]
)
