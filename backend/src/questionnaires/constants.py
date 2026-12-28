from enum import StrEnum

import pyarrow as pa

from src.questionnaires.schemas import QuestionnaireRunParams
from src.shared.analysis import AnalysisModule

# author_v3 is Listing 1 of arXiv:2611.16586, with the questionnaire's own scale in place
# of the paper's and a rule against instructions hidden in posts.
PROMPT_VERSION = "author_v3"
# How the prompt tells the LLM to answer when the posts are not enough.
NO_ANSWER = "NA"
# With less text than this the LLM invents a profile instead of answering NA.
MIN_WORDS = 100
# Bytes, not characters: Hebrew takes about four times as many tokens per character as
# English, and the LLM refuses a prompt longer than its context window.
MAX_POSTS_BYTES = 12_000


class AnswerStatus(StrEnum):
    """Why an item has a score, or has none."""

    ANSWERED = "answered"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    NOT_ENOUGH_DATA = "not_enough_data"
    INVALID_RESPONSE = "invalid_response"
    POSTS_TOO_LONG = "posts_too_long"
    TIMED_OUT = "timed_out"
    POSTS_REFUSED = "posts_refused"


# One row per author and item, so questionnaires of every length share one schema.
RESULT_SCHEMA = pa.schema(
    [
        pa.field("author_id", pa.string(), nullable=False),
        pa.field("item_id", pa.string(), nullable=False),
        pa.field("status", pa.string(), nullable=False),
        # As answered, before reverse scoring; null unless status is "answered".
        pa.field("score", pa.int8()),
        # The posts sent to the LLM, newest first; empty when the author was not sent.
        pa.field("post_ids", pa.list_(pa.string()), nullable=False),
        # The LLM provider asked, by its registered name; null when the author was not sent.
        pa.field("provider", pa.string()),
        # The model name the provider's answer gave; null without an answer, or if it gave none.
        pa.field("model_reported", pa.string()),
    ]
)

MODULE = AnalysisModule(
    name="questionnaire",
    version="2",
    params_model=QuestionnaireRunParams,
    batch_unit="AUTHOR",
    batch_size=10_000,
    # A slow model may need minutes per author, and a batch must end within 10 (ADR 0005).
    authors_per_batch=1,
    result_schema=RESULT_SCHEMA,
)
