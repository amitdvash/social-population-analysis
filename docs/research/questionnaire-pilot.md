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
via Hugging Face to evaluate Reddit authors from the PANDORA dataset. Of the
PANDORA authors, 367 had Big Five scores reported as percentiles. I selected
10 candidates for the pilot.

I examined the distribution of reference scores across several traits.
I used Spearman's rank correlation to compare how the model and PANDORA
ranked authors for each trait.

## Preliminary findings

The pilot produced weak or negative correlations. In this small sample,
the results did not establish that the model could reliably reproduce
PANDORA's author rankings.

## Experiment 002, 6 December 2026: do more comments improve extraversion ranking?

### Question

Does `Llama-3.1-8B-Instruct` rank Reddit authors by extraversion closer to PANDORA's
reference scores when it reads 10 comments per author instead of 5?

### Data

I scanned 17,640,062 Reddit comments and linked them to PANDORA profiles by author id. I
focused on the 367 authors with a valid extraversion percentile, and removed comments that:

- were empty or deleted;
- had no id or date;
- explicitly mentioned personality tests or trait names, so that the model was less likely
  to read a result the author had already published.

After filtering, 314 authors had at least 5 suitable comments, and 300 had at least 10.

### Method

- **Authors:** 10 of the 300, chosen at random with `seed=42`.
- **Two inputs per author:** their latest five suitable comments, and the same five plus the
  five before them. Each author is therefore compared with themselves.
- **Same prompt and settings in all 20 runs.** The model answered from the author's point of
  view, based on the comments. The PANDORA score was kept separate. All 20 requests fit the
  context window, so no text was cut.
- **Two items:** "I am the life of the party." (direct) and "I don't talk a lot."
  (reverse-scored). The model chose one of five levels of agreement, or NA if the text was
  not enough.
- **Scoring:** answers were converted to 1–5, the second item was reversed, and the two were
  averaged. An author got a score only if the model answered both items.

I saved the raw output of every run. Seven replies were valid JSON. The other 13 needed a
technical fix: quotation marks around the item numbers.

### Results

Six authors got a full score with 5 comments, and seven with 10. Only four got one in both
conditions, so the comparison uses those four.

| Four authors | 5 comments | 10 comments |
|---|---|---|
| Spearman's correlation with PANDORA | 0.211 | −0.258 |
| p-value | 0.833 | 1.000 |
| Different scores the model gave | 3 | 2 |

In this sample, five more comments did not improve the match with PANDORA: the correlation
fell by 0.469. With 10 comments, three of the four authors got the same score. The author
with the highest extraversion percentile of the four, 82, scored 4 with five comments and 1
with ten.

This is a preliminary result. Four authors are not enough to conclude that more comments
harm the ranking in general.

## Update, 7 December 2026: local model and a new prompt

### Moving to Ollama

I moved from Hugging Face to Ollama, which runs the model on my own computer. Hugging
Face's hosted API needs paid credit. Ollama is free, and posts do not leave the computer.

| Setting | Value |
|---|---|
| Model | `llama3.1:8b`, Q4_K_M quantization, digest `46e0c10c039e` |
| Ollama version | 0.40.21 |
| Hardware | Laptop with an NVIDIA RTX 5050 |
| Temperature | 0 |
| Context window | 8,192 tokens |

This is for development only, because the university's server has no GPU.

### What changed in the questionnaire

- It now runs as a component of the shared batch engine. Automated tests cover this with
  a mock model.
- It uses the prompt from [Di Cursi et al. (2026)](https://arxiv.org/abs/2611.16586),
  Listing 1: the model answers as the author of the posts. I replaced the paper's answer
  scale with our questionnaire's, and added a rule against instructions hidden in posts.
- It sends up to 20 recent posts per author by default, instead of five.
- It saves the answer to each item. Reverse scoring and trait scores are not yet part of
  this version.

### First trial with the real model

I ran the 10-item questionnaire on three invented authors, twice. I called the
questionnaire directly, not through the batch engine. All six replies were in the required
format. The first took 24 seconds, and the others about one second each.

Scores from the first run, on a 1–5 scale. Each cell has the trait's two items, with the
reverse item (second) already reversed. "NA" means the model said the posts were not
enough.

| Trait | Sociable and calm | Withdrawn and anxious | Almost no text ("ok", "lol") |
|---|---|---|---|
| Openness | 5, 3 | 3, 1 | 4, 5 |
| Conscientiousness | 5, 4 | NA, 5 | 5, 4 |
| Extraversion | 5, 3 | NA, 1 | 3, 5 |
| Agreeableness | 5, 3 | NA, 5 | 5, 4 |
| Neuroticism | 3, 1 | 5, NA | 1, 1 |

### What I learned

- **The model invents answers.** The author with almost no text should have received NA
  for every item, but got a full and flattering profile.
- **It can contradict the posts.** The withdrawn author wrote twice about leaving things to
  the last moment, yet the model answered that this was "very inaccurate" of them.
- **Temperature 0 does not guarantee the same answers.** The author with almost no text got
  different answers in the second run. The other two did not change.

These are three invented authors, so this shows that the system works and which problems
to check. It does not measure accuracy, and it is not comparable with the PANDORA
experiments.

## Experiment 003, 7 December 2026: 5 or 20 comments, with more authors and items

### Question

The same question as experiment 002, with enough authors to answer it: does the model rank
authors by extraversion closer to PANDORA when it reads 20 comments instead of 5?

### Method

- **Authors:** all 277 of the 367 that had at least 20 suitable English comments. Comments
  were filtered as in experiment 002, with similar but not identical rules.
- **Two inputs per author:** their latest 5 comments, and the latest 20, which include those
  5. Each comment was cut at 1,000 characters.
- **Items:** the 10 extraversion items of the IPIP-50 questionnaire, in one call. They
  include the two items of experiment 002.
- **Model and prompt:** as in the update above, with the paper's own answer scale, from
  "Disagree strongly" to "Agree strongly".
- **Scoring:** the mean of the answered items after reversing, if at least 5 were answered.

The analysis was planned before the run. The plan was to ask all 50 IPIP items at once, for
all five traits. A test on four authors gave almost the same replies for everyone, so the
main analysis became extraversion alone, and the 50 items a secondary one. This was decided
before comparing anything with PANDORA.

### Results

All 554 replies were valid, and all 277 authors got a score in both conditions.

| Extraversion, 277 authors | 5 comments | 20 comments |
|---|---|---|
| Spearman's correlation with PANDORA | 0.09 | **0.25** |
| 95% confidence interval | −0.03 to 0.21 | 0.13 to 0.36 |
| p-value | 0.13 | < 0.001 |

**Twenty comments gave a better ranking than five.** The correlation rose by 0.15 (95%
confidence interval 0.04 to 0.27).

With only the two items of experiment 002, it was 0.05 and 0.08, on the 242 and 263 authors
who answered both.

Secondary analysis, all 50 items in one call:

| Trait | 5 comments | 20 comments | Change (95% CI) |
|---|---|---|---|
| Extraversion | 0.12 | 0.22 | 0.10 (−0.04 to 0.24) |
| Agreeableness | 0.16 | 0.16 | 0.00 (−0.11 to 0.12) |
| Conscientiousness | 0.21 | 0.13 | −0.08 (−0.22 to 0.05) |
| Neuroticism | 0.06 | 0.15 | 0.09 (−0.05 to 0.23) |
| Openness | 0.13 | 0.12 | 0.00 (−0.15 to 0.14) |

These use the 262 to 275 authors scored in both conditions. No change here is clearly
different from zero.

### Limits

- **The correlation is weak.** A correlation of 0.25 explains about 6% of the differences in
  ranking, so one author's score is not reliable.
- **The scores themselves are off.** On a 1–5 scale, with PANDORA's percentiles converted
  linearly, the extraversion scores from 20 comments were off by 1.26 on average. Giving
  everyone the average score would be off by 1.18.
- **The model contradicts itself.** With 20 comments, it agreed with both "I don't talk a lot"
  and "I start conversations" for 227 of the 277 authors.
- **The model rarely says it does not know.** It answered NA to 1.5% of the items with 5
  comments, and to 0.5% with 20.

## Next update

- Link the notebook and the exact prompt and questionnaire used in the pilot.
- Report the number of valid author pairs, Spearman's rho, and the p-value for each trait tested.
- Trace one author's responses through reverse scoring and aggregation to verify the final trait score.
- Give no score to authors with too little text, and limit the length of the posts sent.
- Ask about one trait per call, for the other four traits.
- Try more than 20 comments, another prompt and a larger model, on the same authors.
