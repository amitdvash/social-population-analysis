# PANDORA pilot: Estimating Big Five traits from Reddit comments

**Author:** Tamara Tsur  
**Pilot period:** November 2026

## Research question

For each Big Five trait, do authors with higher PANDORA reference scores
also receive higher scores when a language model evaluates their Reddit comments?

## Questionnaire implementation

I implemented a demo questionnaire with 10 items covering the five traits.
The pipeline selects up to five recent valid posts per author by default and
filters out posts that explicitly mention personality test results.

The model receives the selected posts and questionnaire items together.
The pipeline validates item IDs and scores, handles missing answers, and
applies reverse scoring where required. I tested this flow with a mock provider.

## Pilot setup

In a separate Google Colab experiment, I used `meta-llama/Llama-3.1-8B-Instruct`
via Hugging Face to evaluate Reddit authors from the PANDORA dataset. After
filtering, 367 authors met the selection criteria. I selected 10 candidates
for the pilot.

I examined the distribution of reference scores across several traits.
I used Spearman's rank correlation to compare how the model and PANDORA
ranked authors for each trait.

## Preliminary findings

The pilot produced weak or negative correlations. In this small sample,
the results did not establish that the model could reliably reproduce
PANDORA's author rankings.

## Next update

- Link the notebook and the exact prompt and questionnaire used in the pilot.
- Report the number of valid author pairs, Spearman's rho, and the p-value for each trait tested.
- Trace one author's responses through reverse scoring and aggregation to verify the final trait score.