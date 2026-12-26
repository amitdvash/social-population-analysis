# Social Population Analysis

Research platform for a Ben-Gurion University lab: upload social-media datasets and
run LLM questionnaires, emotion analysis and topic modeling on them.

Architecture, product decisions and team workflow: [`docs/team-guide.md`](docs/team-guide.md).

## Use it

To run the platform for a lab, on a server or on one computer, clone the repository and
run `./setup.sh` from its folder. The guide says what to prepare, how to update, back up
and fix problems: [`docs/deployment.md`](docs/deployment.md).

## Develop it

To run the site from your own source and change it, follow
[`docs/development.md`](docs/development.md): from `git clone` to a working local site,
the checks CI runs, and the Claude Code setup.

## Data

Never commit data. Sample datasets are shared outside the repository.
