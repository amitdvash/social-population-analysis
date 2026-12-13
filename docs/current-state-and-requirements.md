# Task 1: Current State Research and Requirements - Social Population Analysis Platform

## 1. Abstract

We are building a research platform that lets social scientists compare populations on social media without writing code. The client is Noa Tal from Prof. Rami Puzis's lab at Ben-Gurion University, whose studies compare groups such as doctors and nurses during the COVID-19 pandemic, or firefighters in several countries during major wildfires, using datasets of thousands of authors and millions of posts from Twitter (X).

Today each study is rebuilt from scratch in Jupyter notebooks: loading, cleaning, running models, plotting and interpreting. The stages repeat from study to study, yet the work requires programming skills, results are hard to reproduce across studies, and long runs are lost when a session fails. The lab's newest method, scoring each author on a validated psychological questionnaire with a large language model (LLM), has no tool at all.

The platform turns this process into one shared web environment. A researcher uploads a dataset, runs psychological questionnaires, emotion analysis and topic modeling as background jobs that resume after failures, and compares populations through visualizations. Projects are shared between lab members, questionnaires are kept in a reusable library, and every run records its model, prompt and parameters so results can be reproduced.

A review of ten existing systems found no tool that covers this need. Commercial social listening platforms serve marketing and are closed to new analyses; academic tools such as 4CAT and Communalytic work at the level of individual posts; psychological text tools such as LIWC-22 offer fixed measures. Our platform differs in three ways: the whole study happens in one place, from upload to the comparison of populations, with no notebook on the side; authors and the populations they form are the unit of analysis; and new models, analyses and LLM-based methods are added through a defined interface without changing the rest of the system.

The platform runs on a university server and is intended for the lab's researchers, about five users. The main risk is scientific: the validity of LLM questionnaire scores. We address it with a validation experiment against human ratings, and by presenting scores as research estimates rather than diagnoses.

## 2. Current State Research

### 2.1 The Client

The client is Noa Tal, a researcher in Prof. Rami Puzis's lab at Ben-Gurion University of the Negev. Her research compares populations on social media: she takes two or three groups from the same domain and asks how they differ in psychological state and discourse. Typical studies compare doctors and nurses during the COVID-19 pandemic to see which group showed greater psychological distress, or firefighters in several countries during major wildfires.

The data in these studies is English text from Twitter (X): datasets of a few thousand authors and up to millions of posts. Noa is the primary client and first user of the system; other researchers in the lab who run similar studies are its secondary users.

### 2.2 Existing Work Process

Today every study is built from scratch in Jupyter notebooks. Each study goes through the same stages:

1.  Load the raw dataset into a new notebook.

2.  Explore it with visualizations to see what the data contains.

3.  Clean and organize the data.

4.  Run a machine learning pipeline: sentiment and emotion models, topic modeling and other analyses.

5.  Apply explainability methods to interpret the results.

6.  Compare the populations and write the paper.

Scoring authors on psychological questionnaires with an LLM is a newer direction. Noa has tried versions of it in earlier work, each time implemented ad hoc for that study.

### 2.3 Existing Problems

The studies are nearly identical in structure, yet each one starts from zero. This creates five problems the system must solve:

1.  **Repeated work.** Loading, cleaning, running models and plotting are rebuilt for every study, although only the populations and the research question change.

2.  **Experts only.** The process requires programming and machine learning skills. A researcher without that background cannot run a study alone.

3.  **Inconsistent comparisons.** Each notebook makes its own preprocessing and model choices, so results from different studies are hard to compare or reproduce.

4.  **No tool for questionnaire scoring.** Running a validated psychological questionnaire on each author with an LLM has no ready-made tool. Each attempt is new code, with no shared questionnaire library and no record of which prompt and model produced which scores.

5.  **Scale and long runs.** Millions of posts and thousands of LLM calls do not fit comfortably in a notebook session. A crash or a closed laptop means starting over.

### 2.4 Existing Similar Systems

Most existing systems analyze posts; our system analyzes authors and the populations they form. No reviewed system lets a researcher who does not program run a whole study in one place: author-level analysis of their own dataset, comparison of populations and results, in an analysis layer that can be extended with new models or LLM-based analyses. We reviewed nine active systems in three groups, plus one discontinued system kept for historical comparison. Product facts were checked against official sites and documentation on 4 December 2026.

A distinction matters for the comparison. Our system runs a questionnaire: an LLM reads an author's posts and answers each item of a validated questionnaire on the author's behalf, and the answers are scored by the questionnaire's own rules. Tools such as LIWC-22 and Receptiviti instead compute fixed psycholinguistic measures from word use, and Apply Magic Sauce predicts a fixed set of traits with a trained model. These are different methods, not weaker or stronger versions of the same one.

#### Commercial social listening platforms

**[<u>Brandwatch Consumer Research</u>](https://www.brandwatch.com/products/consumer-research/features/).** A cloud platform for brands and market researchers that collects and analyzes posts from social media, news and forums at very large scale. It offers sentiment, key topics, audience segmentation, custom classifiers, dashboards and alerts through a no-code interface, and an upload API for first-party text such as surveys (Brandwatch, n.d.-a).

- *Advantages over our system:* far wider data coverage, historical archives, real-time monitoring and mature enterprise reporting.

- *Disadvantages:* built for brand monitoring: its analyses describe conversations and audiences, not individual authors as research subjects. Researchers cannot add their own analyses or models, the data lives in Brandwatch's cloud, and pricing is by quote with no academic plan found (Brandwatch, n.d.-b).

**[<u>Talkwalker (Lumen by Talkwalker)</u>](https://www.talkwalker.com/).** A social listening and media monitoring platform with topic and channel analytics, custom dashboards, alerts and AI summaries. An API lets organizations upload their own documents into a project (Talkwalker, n.d.-a, n.d.-b).

- *Advantages:* broad multichannel monitoring and ready-made analytics.

- *Disadvantages:* the same marketing orientation as Brandwatch. Its analyses are fixed by the vendor, uploaded data stays in Talkwalker's cloud, and every plan is a custom quote.

**[<u>Meltwater Social Listening</u>](https://www.meltwater.com/en/capabilities/social-listening).** Media intelligence covering X, Reddit, news and forums, with sentiment, themes, narrative analysis and dashboards. Its Bring Your Own Content feature imports surveys and internal data (Meltwater, n.d.-a, n.d.-b).

- *Advantages:* strong media monitoring, governance and trend reporting for large teams.

- *Disadvantages:* aimed at communications teams tracking narratives over time, not at analyzing a fixed research dataset. It is closed to custom analyses, and pricing is sales-led with no free trial or academic plan (Meltwater, n.d.-c).

#### Academic and open-source research tools

**[<u>4CAT Capture and Analysis Toolkit</u>](https://4cat.nl/).** An open-source web platform from the University of Amsterdam's Digital Methods Initiative, built for researchers who do not program. Users collect data or upload CSV files, then run analysis "processors" such as LDA topic modeling and visualizations. Since 2025 an LLM Prompting processor can send prompts to local models via Ollama or to commercial APIs (Digital Methods Initiative, 2026). It is self-hosted, usually with Docker. Its predecessor, DMI-TCAT, was archived in January 2025 and is no longer maintained (Digital Methods Initiative, 2025).

- *Advantages:* architecturally the closest system to ours: self-hosted, open source and extensible with new processors. It is mature and actively released.

- *Disadvantages:* 4CAT is a broad toolkit for digital methods, with dozens of data sources and over a hundred processors. For a lab that runs one kind of study, most of it is noise, and the workflow the lab needs is not there: each processor turns one dataset into another, with no author entity and no notion of a population. Comparing two populations means running two processor chains, exporting the results and joining them in a notebook, which is the process described in section 2.3. Its LLM processor is generic prompting, with no questionnaire library or scoring, and an interrupted job starts over, which is costly for multi-day paid LLM runs.

*Why not build on 4CAT?* Adding a questionnaire processor to 4CAT was a real alternative, and the questionnaire step alone could be built there. We chose a dedicated platform for three reasons. First, the lab's need is the whole study in one place: upload, author-level analyses, comparison of populations and results, with no notebook on the side. In 4CAT that would require changing its data model and its job engine, not adding a processor. Second, a general-purpose toolkit of this size is more than five researchers need, and a focused interface with a short, fixed workflow is easier for non-programmers to learn. Third, extending 4CAT means maintaining a fork of a large codebase we do not control, whose core can change upstream; a smaller platform built around this workflow is one the lab can maintain. We use 4CAT as a design reference.

**[<u>Communalytic</u>](https://communalytic.org/).** A no-code computational social science platform from Toronto Metropolitan University. It imports CSV, Excel or JSON datasets (with templates for X, Reddit and Telegram) and offers sentiment, toxicity, network analysis and a Topic Analyzer with interactive 3D maps (Communalytic, n.d.-a). The Topic Analyzer uses VoyageAI embeddings, UMAP and HDBSCAN, close to the BERTopic pipeline, and runs as a background job (Communalytic, 2026).

- *Advantages:* a polished no-code product with data collectors, network analysis and dataset sharing in its Team tier. Its upload, background analysis and visual exploration flow is the closest to ours in user experience.

- *Disadvantages:* post-level analyses only, on a closed platform: researchers cannot add models or analyses of their own. It is hosted SaaS, topic analysis sends text to an external embedding provider, and the free tier limits uploads to 10 MB (Communalytic, n.d.-b).

#### Psychological text analysis tools

**[<u>LIWC-22</u>](https://liwc.app/).** The standard dictionary-based tool in psychology research. It computes over 100 psycholinguistic dimensions (affect, cognition, social processes) from word counts, supports custom dictionaries, and runs entirely on the user's computer (LIWC, n.d., 2026).

- *Advantages:* decades of validation, fully reproducible results and strong privacy.

- *Disadvantages:* a single-user desktop tool with fixed, dictionary-based measures, where custom dictionaries are the only extension point. No embedding-based topic modeling, no collaboration, and a paid license.

**[<u>Receptiviti</u>](https://www.receptiviti.com/).** A commercial language psychology API that computes Big Five, emotion, cognition and other measures from text, with a CSV upload tool and a beta visualization interface (Receptiviti, n.d.-a, n.d.-b). A containerized API can run inside an organization's own infrastructure (Receptiviti, n.d.-c).

- *Advantages:* mature, normed psychological measures and an on-premise option.

- *Disadvantages:* a fixed set of frameworks, so researchers cannot add arbitrary questionnaires. Its topic view uses a predefined taxonomy rather than topic modeling. The Web API starts at \$500 per month, and core frameworks such as Big Five cost \$1,000 each (Receptiviti, 2026).

**[<u>Apply Magic Sauce</u>](https://applymagicsauce.com/).** A non-profit API from the University of Cambridge Psychometrics Centre that predicts Big Five and other traits from digital footprints, including text. Its text model was trained on Facebook status updates against questionnaire scores of real participants (Apply Magic Sauce, n.d.-a).

- *Advantages:* its predictions are validated against real self-report scores, a methodological strength our system does not have.

- *Disadvantages:* fixed traits only, with no custom questionnaires or per-item results. It is an API, not an end-to-end platform. Free for academics up to 1,000 profiles per month, subject to approval (Apply Magic Sauce, n.d.-b).

**IBM Watson Personality Insights (discontinued).** A cloud API that inferred Big Five, needs and values from text. IBM announced its sunset in November 2020 and did not merge it into other Watson services (IBM, 2020). It shows earlier demand for psychological inference from text, but it is not an alternative today.

#### General-purpose workflow platforms

**[<u>KNIME Analytics Platform</u>](https://www.knime.com/knime-analytics-platform/).** A free, open-source visual workflow tool for data science. It includes text processing, sentiment, LDA topic modeling and an AI extension that connects to commercial LLMs or to local models via Ollama (KNIME, n.d.-a, n.d.-b, n.d.-c).

- *Advantages:* a huge ecosystem. In principle it can reproduce our entire pipeline: group posts by author, prompt an LLM, compute scores and plot results.

- *Disadvantages:* someone must build and maintain that workflow, including prompts, aggregation and scoring. For psychology and sociology researchers who do not program, this is a real barrier. Collaboration requires the paid Team or Business Hub tiers (KNIME, n.d.-d).

#### Feature comparison

| System            | Own dataset upload | Per-author questionnaire scoring | Sentiment / emotion | Topic modeling | Population comparison | No-code end to end | Shared projects         | Researcher controls where data goes | Extensible with new analyses | Free for academic use |
|-------------------|--------------------|----------------------------------|---------------------|----------------|-----------------------|--------------------|-------------------------|-------------------------------------|------------------------------|-----------------------|
| Brandwatch        | Yes                | No                               | Yes                 | Partial        | Partial (9)           | Yes                | Yes                     | No                                  | Partial                      | No                    |
| Talkwalker        | Yes                | No                               | Yes                 | Partial        | Partial (9)           | Yes                | Partial                 | No                                  | Partial                      | No                    |
| Meltwater         | Yes                | No                               | Yes                 | Partial        | Partial (9)           | Yes                | Yes                     | No                                  | Partial                      | No                    |
| 4CAT              | Yes                | Partial (1)                      | Partial (1)         | Yes            | No                    | Yes (2)            | Partial (datasets only) | Yes (3)                             | Yes                          | Yes                   |
| Communalytic      | Yes                | No                               | Yes                 | Yes            | Not found             | Yes                | Yes (4)                 | No                                  | No                           | Limited tier          |
| LIWC-22           | Yes                | No                               | Partial             | Partial        | No                    | Yes                | Not found               | Yes                                 | Partial (5)                  | No                    |
| Receptiviti       | Yes                | No                               | Yes                 | No             | Not found             | Partial            | Not found               | Partial (6)                         | No                           | No                    |
| Apply Magic Sauce | Partial            | No                               | No                  | No             | No                    | No                 | No                      | No                                  | No                           | Yes (7)               |
| KNIME             | Yes                | Partial (1)                      | Yes                 | Yes            | Partial (10)          | Partial            | Paid tiers              | Yes (3)                             | Yes                          | Yes                   |
| **Our system**    | Yes                | Yes                              | Yes                 | Yes (BERTopic) | Yes                   | Yes                | Yes                     | Yes (8)                             | Yes                          | Yes                   |

Notes: (1) Possible through generic LLM prompting that the user builds; no native questionnaire support. (2) After a technical installation. (3) A local model or a commercial API can be configured; commercial APIs receive the text. (4) Dataset sharing in the paid Team tier. (5) Custom dictionaries only. (6) The container API runs on-premise; the full interface was not found to. (7) Up to 1,000 profiles per month, subject to approval. (8) Datasets, results and the topic and sentiment models stay on the university server. For each run the researcher chooses the LLM: the free mode is a local model that keeps all data in-house, and only the paid mode (OpenRouter, later) sends author posts to an external provider. (9) Audience segments for marketing, not author-level research populations. (10) Possible as a workflow the user builds.

**The gap.** Commercial platforms are stronger at data collection and monitoring, but they serve marketing and are closed to new analyses. 4CAT and Communalytic match our upload, analyze and explore workflow, but they work at the post level. LIWC-22, Receptiviti and Apply Magic Sauce lead on psychological measurement, but with fixed measures. KNIME can assemble everything, but only for users who can build workflows. Our system targets the space between them, on three points: the whole study in one place, from upload to the comparison of populations, with no notebook on the side; authors and populations as the unit of analysis; and an analysis layer where a new model, analysis or LLM-based method is added without touching the rest of the platform.

## 3. Technology Review

We chose mature, widely documented tools that a four-person team working about ten hours a week can learn and maintain, and that run on the single university server we received (8 CPUs, 16 GB RAM, no GPU). For the analysis models, we chose established methods that are cheap to run rather than the strongest methods available. Every model sits behind a replaceable interface, so a better model can be swapped in as a local change.

### Summary of choices

| Layer                   | Chosen                                                                | Main alternatives                                              | Maturity         |
|-------------------------|-----------------------------------------------------------------------|----------------------------------------------------------------|------------------|
| Backend framework       | FastAPI (Python 3.12)                                                 | Django, Flask                                                  | High             |
| Administrative database | PostgreSQL + SQLAlchemy 2 + Alembic                                   | MySQL, SQLite                                                  | Very high        |
| Analytical data storage | Parquet files queried with DuckDB                                     | Rows in PostgreSQL, CSV files                                  | High             |
| Background jobs         | RQ + Redis                                                            | Celery, a database table as a queue                            | High             |
| Frontend                | React + TypeScript + Vite, MUI components                             | Vue, Angular, server-rendered pages                            | Very high        |
| Charts                  | Plotly                                                                | Recharts, Chart.js                                             | High             |
| Deployment              | Docker Compose, nginx, GitHub Actions CI                              | Bare-metal install, Kubernetes                                 | Very high        |
| Topic modeling          | BERTopic                                                              | LDA, NMF                                                       | Medium to high   |
| Emotions                | Transformer classifier trained on GoEmotions (model under evaluation) | Lexicons such as NRC, other fine-tuned transformers            | Medium to high   |
| Sentiment               | To be decided                                                         | Derived from the emotion model, a Twitter-specific transformer | Medium to high   |
| Questionnaire scoring   | LLM prompting per author, through a provider registry                 | Fixed trait-prediction models, lexicon scores                  | Low (new method) |
| LLM access              | Local model via Ollama first, then OpenRouter (free and paid models)  | Direct vendor APIs, self-hosted only                           | Medium           |

### Platform

**FastAPI.** A modern Python web framework with automatic request validation and an OpenAPI schema generated from the code. Compared with Django it is lighter and less opinionated; compared with Flask it adds typing and validation out of the box. Its disadvantage is that authentication and admin screens must be built by hand, which Django provides. We chose it because the team already works in Python, the machine learning libraries are Python, and the generated OpenAPI schema lets us generate TypeScript types for the frontend, so a backend change that breaks the frontend fails at compile time.

**PostgreSQL with Parquet and DuckDB.** Data is split by its nature. Users, projects, jobs and permissions are small, relational and change often, so they live in PostgreSQL, with Alembic managing schema versions. Uploaded datasets (up to millions of posts) and analysis results are large, written once and read in bulk, so they are stored as Parquet files, a compressed columnar format, and queried with DuckDB, an embedded analytical engine. Storing millions of posts as PostgreSQL rows would work but would be slower for column scans and heavier to back up. The cost of the split is two storage systems to keep consistent.

**RQ and Redis.** Analysis runs take minutes to days, so they run as background jobs in separate worker processes. A job survives a web server restart, and a heavy job does not slow the website. Celery is more powerful, but RQ is far simpler to learn and configure, and we do not need Celery's extra features. Jobs are split into two queues: a light queue for LLM calls, which mostly wait on the network and can run many at once, and a heavy queue for CPU-bound models such as BERTopic. A new run therefore starts immediately and runs slower under load instead of waiting behind long runs.

**Batch processing with resume.** Every analysis reads its input in fixed batches, either a range of posts or a group of whole authors, and writes one result file per batch. A batch counts as done only when its file is written atomically. After a crash, the run resumes from the last completed batch, so no LLM call is paid for twice.

**React, TypeScript and MUI.** React has the largest ecosystem and the most documentation of any frontend framework. MUI provides ready-made components, including a free data grid, which saves design work. TanStack Query handles data fetching and polls job status. The cost is a separate build step and a learning curve for teammates new to frontend work.

**Docker Compose.** Each part of the system (database, API, Redis, workers, frontend) runs in its own container, defined once and identical on every developer's machine and on the server. Kubernetes would add orchestration we do not need on one server. Docker isolates our dependencies from the shared university machine and makes deployment and rollback a single command.

### Analysis algorithms

**BERTopic** (Grootendorst, 2022) builds topics from transformer sentence embeddings: it reduces their dimensions with UMAP, clusters them with HDBSCAN, and describes each cluster with a class-based TF-IDF. Compared with LDA, it captures meaning beyond word co-occurrence and works better on short texts such as tweets. Its disadvantages are higher compute cost and results that vary between runs unless seeds are fixed. Embeddings are computed in batches with checkpoints; the clustering step runs once on the whole corpus.

**Emotion classification.** We use a transformer classifier trained on GoEmotions (Demszky et al., 2020), a dataset of 58,000 Reddit comments labeled with 27 emotions plus neutral. A transformer reads context, which lexicon methods such as word lists cannot. The specific model will be chosen by comparing a few public GoEmotions models on a sample of our data, since the training data comes from Reddit rather than Twitter.

**Sentiment.** Not yet decided. The options are to derive sentiment from the emotion model's output, which avoids running a second model on the CPU, or to add a classifier trained on tweets.

**Questionnaire scoring with an LLM.** For each author, the system sends a sample of the author's posts and the questionnaire items to an LLM, asks for an answer to each item on the questionnaire's own scale as a structured response, and computes scores by the questionnaire's scoring rules. Unlike fixed trait-prediction models, this works with any validated questionnaire the researcher adds. Its disadvantage is that it is a new method whose validity is not yet established; section 4.9 addresses this risk. Every run stores the model, prompt version and parameters, so results can be reproduced and compared across models.

**LLM access.** LLM providers are implemented behind one interface and selected by name from a registry. The first provider is a local model served by Ollama on the lab's server, so posts never leave the server; this is the free mode. OpenRouter is added later as another provider, a gateway that offers both free models (slower and lower quality) and paid models through one API, for large runs in a paid mode. Adding it requires no change to the analysis code.

## 4. Requirements and Specification

### 4.1 System Goal

The system lets social science researchers run a full population study on social media data without writing code: upload a dataset, run psychological questionnaires, emotion and topic analyses at the author level, and compare populations through visualizations. It replaces the per-study notebook with one shared research environment where studies are reproducible, long runs survive failures, and new analyses can be added without rebuilding the platform.

### 4.2 Requirements Elicitation

Requirements were gathered in about four meetings with Noa Tal since October 2026, held every one to two weeks; Prof. Rami Puzis and Aviad Elishar attended some of them. We also reviewed Noa's notebooks from previous studies to map the stages every study repeats, and sample datasets to define the data model.

The main conclusions:

1.  **Questionnaire scoring is the top priority.** It is the module Noa needs most and the one with no existing tool.

2.  **Visualizations instead of statistical tests.** An early requirement for built-in statistical tests was dropped; researchers will compare populations visually and run formal tests themselves.

3.  **The authors are the unit of analysis.** Studies compare groups of people, so every analysis must aggregate to the author and then to the population.

4.  **A free mode is mandatory.** The lab has no budget for LLM usage, so the system must offer a free mode, slower and of lower quality, while letting a user run at larger scale with a paid account.

5.  **Small user base, shared work.** The system is private to the lab, with about five real users, but researchers work together, so projects must be shared between members.

6.  **Reusable questionnaires.** Researchers reuse validated questionnaires across studies, which led to a questionnaire library with public and private questionnaires.

7.  **English interface.** The data and the publications are in English, so the interface is in English.

### 4.3 Functional Requirements

The requirements are split into three priority levels. **Must** is the committed scope; **Extension 1** and **Extension 2** are built in order if time allows. Detailed user stories for each module live in the project repository (docs/requirements/). Mockups of the main screens appear in section 4.5.

| ID    | Requirement                                                                                                                                                                                                                                                    | Module         | Priority    |
|-------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------|-------------|
| FR-1  | A user logs in with email and password; the admin creates accounts (no self-registration) and can deactivate users and reset passwords.                                                                                                                        | Accounts       | Must        |
| FR-2  | A user creates a project; the owner adds and removes members. Only members and the admin see a project and its data.                                                                                                                                           | Projects       | Must        |
| FR-3  | A member uploads an authors file and a posts file (CSV) and maps their columns to the system's author and post schema.                                                                                                                                         | Datasets       | Must        |
| FR-4  | On upload, the system validates the data and reports how many rows were accepted and rejected, and why.                                                                                                                                                        | Datasets       | Must        |
| FR-5  | The system shows basic dataset visualizations: post counts, authors, and distributions over time.                                                                                                                                                              | Datasets       | Must        |
| FR-6  | A member can define populations in a dataset by choosing a column of the authors file as the population label. The column is optional and may hold at most four distinct values; each value is a population. Without a label, all authors form one population. | Datasets       | Must        |
| FR-7  | Analysis results are shown per population, side by side, and a run can be limited to one population.                                                                                                                                                           | All analyses   | Must        |
| FR-8  | A member runs a psychological questionnaire on a dataset's authors: picks a questionnaire, the authors to score, the number of posts per author and the LLM. A free LLM mode (slower, lower quality) is available to every user at no cost.                    | Questionnaires | Must        |
| FR-9  | Results show the score of each author and the distribution of answers per questionnaire item, per population.                                                                                                                                                  | Questionnaires | Must        |
| FR-10 | Every analysis runs as a background job. The user sees its status and progress, can cancel it, and can resume an interrupted or failed run from its last completed batch.                                                                                      | Jobs           | Must        |
| FR-11 | Every run stores its parameters, model and prompt version, so the result can be traced and reproduced.                                                                                                                                                         | All analyses   | Must        |
| FR-12 | A member runs emotion analysis and sees emotion scores per author and per population.                                                                                                                                                                          | Emotions       | Extension 1 |
| FR-13 | A member runs topic modeling with chosen parameters and sees the topics, a topic map and their share per population.                                                                                                                                           | Topics         | Extension 1 |
| FR-14 | A questionnaire library: users add questionnaires, mark them public or private, and reuse public ones across projects.                                                                                                                                         | Questionnaires | Extension 1 |
| FR-15 | A screen for managing project members.                                                                                                                                                                                                                         | Projects       | Extension 1 |
| FR-16 | A user connects a personal LLM account and runs analyses at their own token cost.                                                                                                                                                                              | LLM access     | Extension 2 |
| FR-17 | Before a paid run, the system estimates its cost, and the user can filter authors or posts to reduce it.                                                                                                                                                       | LLM access     | Extension 2 |

### 4.4 Non-Functional Requirements

| Area            | Requirement                                                                                                                                                                                                                                                                     |
|-----------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Server          | One BGU virtual machine running Ubuntu Server: 8 CPUs, 16 GB RAM, 82 GB disk, no GPU. The app and the analysis models run on this machine.                                                                                                                                      |
| Users and load  | About 5 real users; the system must support 100 concurrent sessions.                                                                                                                                                                                                            |
| Data volume     | Datasets of a few thousand authors and up to millions of posts. No component loads a full dataset into memory: data is read and processed in batches.                                                                                                                           |
| Responsiveness  | A new run starts immediately, even when other runs are active; under load it runs slower instead of waiting in line. Each user may have up to 2 active runs, so one person cannot take all capacity.                                                                            |
| Reliability     | Runs survive a restart of the web server or of Redis. A run interrupted by a crash is detected and can be resumed from its last completed batch, so finished work and paid LLM calls are never repeated.                                                                        |
| Extensibility   | A new analysis module, a replacement model or a new LLM provider is added by implementing a defined interface and registering it, without changes to other modules. Analysis modules never depend on each other.                                                                |
| Security        | HTTPS only, with only port 443 open to the internet; administrative access to the server (SSH) requires the BGU VPN. Passwords are hashed with Argon2, sessions use signed tokens in protected cookies, and login is rate limited. Users see only projects they are members of. |
| Data control    | Datasets and results stay on the university server. For each run the researcher chooses the LLM, and therefore whether author posts leave the server. API keys are stored encrypted and never logged.                                                                           |
| Reproducibility | Uploaded data is never modified. Each run records the dataset version, parameters, model and prompt version.                                                                                                                                                                    |
| Usability       | A fully visual interface in English; no step of a study requires code.                                                                                                                                                                                                          |
| Maintainability | Every change passes automated checks (linting, type checks, tests) in CI before merging; deployment to the server is a single Docker Compose command.                                                                                                                           |
| Backup          | Open. We plan a nightly backup of the database and the analysis results to a target outside the server, keeping seven days. The method and target will be agreed with Sahar, the university's server and IT lead.                                                               |

### 4.5 User Interface Design

The screens were designed in Figma using a shared UI kit, so every screen looks the same and is built from the same components. The four main screens of the flow are shown below. All data in the figures is for illustration only.

**Figure 1. Upload dataset.** The researcher uploads the authors file and the posts file (CSV) and chooses which column in each file holds each field. Required fields are marked with an asterisk (\*).

![Upload dataset: map columns](images/current-state/figure-1-upload-dataset.png)

**Figure 2. Run a questionnaire.** The researcher chooses the questionnaire, the authors, the number of posts per author and the LLM.

![Run a questionnaire](images/current-state/figure-2-run-questionnaire.png)

**Figure 3. Run progress.** The run works in the background. The page shows its progress and the parameters saved with it, so the results can be reproduced.

![Run progress](images/current-state/figure-3-run-progress.png)

**Figure 4. Results.** The scores of each population, and how the LLM answered each questionnaire item.

![Results](images/current-state/figure-4-results.png)

### 4.6 Data

| Aspect          | Description                                                                                                                                                                                                                |
|-----------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Source          | Social media datasets collected by the lab for its studies, mainly from Twitter (X). Researchers upload them; the system does not collect data itself.                                                                     |
| Format          | Two CSV files per dataset: an authors file and a posts file. On upload, the researcher maps their columns to the system's schema.                                                                                          |
| Language        | English.                                                                                                                                                                                                                   |
| Volume          | A few thousand authors and up to millions of posts per dataset.                                                                                                                                                            |
| Schema          | Authors: ID, username, number of posts and platform-specific metadata. Posts: ID, author, text, creation time (UTC), language and metadata. The schema is platform-neutral, so Reddit or other sources fit the same model. |
| Populations     | Optional. The researcher may choose one column of the authors file, with at most four distinct values, as the population label (for example doctors and nurses). Without one, all authors form a single population.        |
| Results         | Every analysis run produces a result table per author (scores, emotions, topics), stored with the run's parameters.                                                                                                        |
| Validation data | For the questionnaire validation experiment (section 4.10), researchers in the lab rate a sample of 30 to 50 authors by hand.                                                                                              |

### 4.7 Deliverables and Deployment

The system will be deployed on a Ben-Gurion University virtual machine at https://social-analysis.cis.bgu.ac.il, open to users over HTTPS from any network. Administrative access to the server itself requires the BGU VPN. The server is allocated until November 2027.

1.  **A working web platform**, deployed on the university server, covering the Must requirements, with Extension 1 and 2 features as time allows.

2.  **Source code** in a GitHub repository, with automated checks and deployment.

3.  **Technical documentation:** requirements per module, architecture decision records, and a guide for developers adding a new analysis module.

4.  **Questionnaire validation results:** agreement between LLM scores and human ratings on a sample of authors.

5.  **A demonstration** at the hackathon on 7 January 2027, and the course's final report and presentation.

### 4.8 Expected Users

The system is private to the lab, with about five users at deployment:

- **Noa Tal**, the primary user, who runs population comparison studies.

- **Other researchers and students in Prof. Rami Puzis's lab** who run similar studies, working in shared projects.

- **A lab administrator**, who creates accounts and manages users and projects.

### 4.9 Challenges, Risks and Alternatives

The largest risk is scientific, not technical: the platform can work perfectly while the LLM scores turn out not to be reliable enough for research.

| Risk                                                                      | Impact                                                   | Mitigation                                                                                                                                         | Alternative                                                                                           |
|---------------------------------------------------------------------------|----------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------|
| LLM questionnaire scores are not valid                                    | The core module gives results researchers cannot publish | A validation experiment against human ratings (section 4.10); results are presented as a research estimate of traits in text, never as a diagnosis | Try other text-selection strategies or stronger models; the platform still serves emotions and topics |
| The local LLM is slow on CPU                                              | Large free runs take days or give poor scores            | Demo samples, batching, one call per author for the whole questionnaire, and the paid mode (OpenRouter) for large runs                             | The university GPU cluster                                                                            |
| Team capacity (about 6 to 7 hours a week per person in practice)          | Not all features are ready                               | Commit only to the Must scope; re-estimate after each sprint; extensions are optional                                                              | Move Extension 1 features to the second semester                                                      |
| Server resources: no GPU, 16 GB RAM                                       | CPU-bound models (BERTopic, emotions) are slow           | A separate queue for heavy jobs, batch processing and memory limits                                                                                | Request access to the university GPU cluster                                                          |
| Ethics and data policy may restrict sending posts to an external provider | The paid mode cannot be used for some datasets           | The researcher chooses the LLM per run, so each study can follow its own ethics approval                                                           | Stay with the local model, keeping all data on the server                                             |
| Dependency on one LLM gateway (outage, price or policy change)            | Runs stop or cost more                                   | Providers sit behind one interface                                                                                                                 | Switch provider in configuration                                                                      |
| Long runs fail midway                                                     | Lost time and repeated paid calls                        | Checkpoint per batch and resume from the last completed batch                                                                                      | None needed                                                                                           |
| Data loss on the server                                                   | Results of long runs are lost                            | Nightly backups (open, see 4.4)                                                                                                                    | Re-run from the original files                                                                        |
| The full platform is not ready in time                                    | The lab is left without a working questionnaire tool     | Must scope first; the questionnaire module is built before emotions and topics                                                                     | Implement the questionnaire step as a processor in 4CAT (section 2.4)                                 |

### 4.10 Tools and Methods

The technologies and algorithms are described in section 3. This section covers how we work and how the questionnaire module will be validated.

**Development method.** We work in two-week sprints, each closed with a demonstration to Noa and her feedback feeding the next sprint. Tasks are managed as GitHub issues on a project board. Every change goes through a pull request with peer review and automated checks (linting, type checks, tests) before merging, and every merge to the main branch is deployed to the server. Architecture decisions are recorded as short decision records in the repository.

**Questionnaire validation experiment.**

1.  **Define with Noa:** a real questionnaire (for example PHQ-9), a success criterion set in advance, and two or three strategies for choosing each author's texts (a time window that matches the questionnaire, a fixed sample of recent posts, or a token budget).

2.  **Sample:** 30 to 50 authors from a real dataset.

3.  **Human rating:** researchers in the lab rate the same authors.

4.  **LLM scoring:** run the questionnaire on the sample once per text-selection strategy.

5.  **Measure:** agreement between the LLM and the human ratings (for example weighted Cohen's kappa), and stability across repeated runs.

6.  **Decide:** choose the strategy and prompt that meet the success criterion and make them the defaults. Authors with too little text receive the status "not enough data" rather than a score.

### 4.11 Schedule

The first milestone is the hackathon on 7 January 2027. Its target is one scenario working end to end on the server with a real dataset: a researcher logs in, opens a project, uploads a dataset, runs a questionnaire in the background, follows its progress, and sees a results table per author with a basic chart and a CSV download.

| Period                              | Goal                                                               | Main work                                                                                                                       |
|-------------------------------------|--------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| Sprint 1 (22/10 to 4/11/2026)       | Infrastructure and a first questionnaire run from the command line | Repository, CI, Docker, server request; canonical schema; first questionnaire prompt                                            |
| Sprint 2 (5/11 to 18/11/2026)       | Platform foundations                                               | Database migrations, authentication, batch processing engine                                                                    |
| Sprint 3 (19/11 to 2/12/2026)       | Close open work                                                    | Projects, HTTPS and DNS on the server, jobs design                                                                              |
| Sprint 4 (3/12 to 16/12/2026)       | The scenario works through the API                                 | Background jobs, dataset upload API, questionnaire module on the batch engine, login screens                                    |
| Sprint 5 (17/12 to 30/12/2026)      | The scenario works in the website, on the server                   | Frontend deployment, upload and questionnaire screens, results table and chart, resume of interrupted runs                      |
| Final week (31/12/2026 to 6/1/2027) | Stabilize, no new features                                         | Security review, server hardening, prompt tuning from the validation experiment, full run on the demo dataset                   |
| 7/1/2027                            | Hackathon                                                          | End-to-end demonstration and presentation                                                                                       |
| Second semester (2027)              | Extensions                                                         | Emotions, topic modeling, questionnaire library, member management; then personal LLM accounts and cost estimates; final report |

The plan is reviewed at the end of every sprint; the second-semester order will be set with Noa after the hackathon.

### 4.12 Team Responsibilities

Each member owns one module end to end (server logic, background jobs and screens) and one cross-cutting area.

| Member           | Module                                                                                                        | Cross-cutting area                                                    |
|------------------|---------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| Amit Dvash       | Platform: authentication and administration, projects and permissions, background jobs, external integrations | Infrastructure, CI and deployment to the server                       |
| Omri Hershkovich | Datasets: upload, schema mapping, visualizations                                                              | Design system: theme and shared interface components                  |
| Tamara Tzur      | Psychological questionnaires                                                                                  | Requirements documents and ongoing contact with Noa on result quality |
| Ran Erez         | Emotions and topic modeling                                                                                   | Shared batch processing engine and test infrastructure                |

Academic advisors: Noa Tal (client), Prof. Rami Puzis and Aviad Elishar.

## 5. Bibliography

Apply Magic Sauce. (n.d.-a). *Prediction API documentation*. Retrieved December 4, 2026, from https://applymagicsauce.com/documentation

Apply Magic Sauce. (n.d.-b). *Research*. Retrieved December 4, 2026, from https://applymagicsauce.com/research

Brandwatch. (n.d.-a). *Enterprise consumer research platform: Features*. Retrieved December 4, 2026, from https://www.brandwatch.com/products/consumer-research/features/

Brandwatch. (n.d.-b). *Pricing & plans for every team*. Retrieved December 4, 2026, from https://www.brandwatch.com/plans/

Communalytic. (2026). *Topic Analyzer*. Retrieved December 4, 2026, from https://communalytic.org/docs/topic-analysis/

Communalytic. (n.d.-a). *File import*. Retrieved December 4, 2026, from https://communalytic.org/docs/communalytic-file-import/

Communalytic. (n.d.-b). *Subscription & tiers*. Retrieved December 4, 2026, from https://communalytic.org/docs/subscription-and-tiers/

Demszky, D., Movshovitz-Attias, D., Ko, J., Cowen, A., Nemade, G., & Ravi, S. (2020). GoEmotions: A dataset of fine-grained emotions. In *Proceedings of the 58th Annual Meeting of the Association for Computational Linguistics* (pp. 4040–4054). https://doi.org/10.18653/v1/2020.acl-main.372

Digital Methods Initiative. (2025). *DMI-TCAT extension for 4CAT* \[Source code\]. GitHub. Retrieved December 4, 2026, from https://github.com/digitalmethodsinitiative/4cat-tcat-extension

Digital Methods Initiative. (2026). *4CAT releases* \[Source code\]. GitHub. Retrieved December 4, 2026, from https://github.com/digitalmethodsinitiative/4cat/releases

Grootendorst, M. (2022). *BERTopic: Neural topic modeling with a class-based TF-IDF procedure* \[Preprint\]. arXiv. https://doi.org/10.48550/arXiv.2203.05794

IBM. (2020). *Watson PI deprecated* \[Online forum post\]. IBM Community. Retrieved December 4, 2026, from https://community.ibm.com/community/user/discussion/watson-pi-deprecated

KNIME. (n.d.-a). *KNIME Analytics Platform*. Retrieved December 4, 2026, from https://www.knime.com/knime-analytics-platform/

KNIME. (n.d.-b). *Get started with AI in KNIME*. Retrieved December 4, 2026, from https://docs.knime.com/ap/latest/ai/overview/

KNIME. (n.d.-c). *Prompt a local model via Ollama*. Retrieved December 4, 2026, from https://docs.knime.com/ap/latest/ai/local-model-ollama

KNIME. (n.d.-d). *KNIME pricing*. Retrieved December 4, 2026, from https://www.knime.com/knime-hub-pricing

LIWC. (2026). *Privacy policy*. Retrieved December 4, 2026, from https://www.liwc.app/help/privacy

LIWC. (n.d.). *Welcome to LIWC-22*. Retrieved December 4, 2026, from https://liwc.app/

Meltwater. (n.d.-a). *Social listening*. Retrieved December 4, 2026, from https://www.meltwater.com/en/capabilities/social-listening

Meltwater. (n.d.-b). *Bring Your Own Content overview*. Retrieved December 4, 2026, from https://developer.meltwater.com/guides/bring-your-own-content/overview/

Meltwater. (n.d.-c). *Meltwater pricing*. Retrieved December 4, 2026, from https://www.meltwater.com/en/pricing

Receptiviti. (2026). *Flexible pricing*. Retrieved December 4, 2026, from https://www.receptiviti.com/pricing

Receptiviti. (n.d.-a). *Frameworks*. Retrieved December 4, 2026, from https://docs.receptiviti.com/frameworks

Receptiviti. (n.d.-b). *Visualization UI: Getting started*. Retrieved December 4, 2026, from https://docs.receptiviti.com/visualization-ui/

Receptiviti. (n.d.-c). *FAQs*. Retrieved December 4, 2026, from https://www.receptiviti.com/faqs

Talkwalker. (n.d.-a). *Pricing*. Retrieved December 4, 2026, from https://www.talkwalker.com/pricing

Talkwalker. (n.d.-b). *Developer portal*. Retrieved December 4, 2026, from https://developer.talkwalker.com/
