# Questionnaire component (#16)

The component estimates one author's questionnaire responses from sampled texts.
It is callable from Python; the pipeline, result persistence and CLI remain in
Ran's tasks (#11-#13) and are deliberately not implemented here.

## Files

- `backend/src/questionnaires/definitions/big_five_demo.json`: original ten-item
  development demo, version 1, with the 1-5 response scale and scoring key.
- `backend/src/questionnaires/prompts/author_v1.txt`: versioned system instruction.
- `backend/src/questionnaires/service.py`: sampling, provider call, validation,
  and trait scoring.
- `backend/src/clients/llm/`: provider protocol, factory and deterministic mock.

The demo statements are project-authored, not a validated personality instrument.
The structure/scale reference supplied for the task was
https://www.truity.com/test/big-five-personality-test; no statements were copied
from that site.

## Calling the service

From `backend/`, with the normal local environment configuration loaded:

```python
from pathlib import Path

from src.datasets.parquet_dao import ParquetDAO
from src.questionnaires.service import estimate_author, load_questionnaire

result = estimate_author(
    ParquetDAO(Path("../data/demo-dataset")),
    author_id="a1",
    questionnaire=load_questionnaire(),
    post_limit=5,
)
print(result.model_dump_json(indent=2))
```

The path must contain canonical `posts.parquet` produced by `build_dataset`.
Pass `load_questionnaire(Path("path/to/definition.json"))` for another definition
with its own statements and scoring key on the supported 1-5 scale.

Sampling streams the DAO's batches and retains at most `post_limit` candidates
between batches. It currently scans the dataset for the requested `author_id`;
this bounds memory but is not optimized for running many authors. Sort order is
`created_at` descending, then `post_id` descending. Only post IDs and text enter
the request: author metadata, including MBTI, and the scoring key stay outside it.
Posts mentioning recognized personality-test/result markers are excluded entirely.
This conservative marker filter can remove harmless mentions and cannot recognize
every paraphrase or language. Review the exclusion policy with the dataset owner
before using real research data; the original files are never modified.

`estimate_author` returns an `AuthorEstimate` with the run ID, author ID,
questionnaire ID/version, prompt version, provider name, selected post IDs,
post limit, validated item estimates and trait summaries. No analysis result files
are written. Provider JSON must contain every item exactly once, with an integer
1-5 for `answered` or null for `insufficient_evidence`. Neutral 3 is a valid answer.
Trait means require all of that trait's items; reverse items use `6 - score`.

The default provider is **mock-deterministic-v1**. It ignores personality evidence
and assigns synthetic 4/2 values to all but the last two items, which are marked
insufficient. These values exercise scoring and validation; they are not model
predictions. For O01=4 and O02=2, the openness mean is 4.

## Verification

Run from `backend/`:

```powershell
uv run pytest tests/questionnaires -v
```

Tests build temporary canonical datasets from the repository's synthetic fixtures.
They cover author isolation, ordering across batches, post limits, result leakage
markers, empty authors, one-call prompt contents, malformed provider responses,
missing evidence, neutral answers and reverse scoring.

## Integration remaining

- Ran: connect the component to the batch pipeline, project/run context, result
  row storage, failure handling and the normal CLI (#11-#13).
- Omri: agree how the author identifier maps into the pipeline's author units and
  which dataset fields/posts disclose self-reported comparison labels.
- Laboratory service owner: supply endpoint, authentication, model name, API
  contract and VPN requirements. Implement that provider behind `get_provider()`
  without vendor calls in the questionnaire service.
