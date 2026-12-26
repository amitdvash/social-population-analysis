# Glossary

| Term | Meaning |
| --- | --- |
| ADR | A short record of an architecture decision: what was decided and why. |
| Batch | A group of texts processed together, so the whole dataset is never in memory. |
| Checkpoint | Where a run that stopped continues from, instead of starting over. |
| CI | Checks that run automatically on every pull request. |
| Connection pool | Open database connections that requests reuse, because opening one is slow. |
| DAO | The class that holds all the database queries of a module. The only code that talks to the tables. |
| DuckDB | An SQL engine for analysis that runs inside the Python process and queries Parquet files directly. |
| Issue | One task in GitHub, with a description and acceptance criteria. |
| Job | One background task, with a status and progress in the `jobs` table. |
| JWT | The token that keeps a user logged in to the site. |
| Migration | A recorded change to the database tables that runs the same way everywhere. |
| Mock server | A fake server that returns example replies by the contract, so the interface can be built before the real one is ready. |
| OpenAPI | A standard format that describes an API. FastAPI generates it. |
| ORM | Working with tables as classes in code instead of writing SQL. |
| Pagination | Returning a list in pages, for example 50 rows at a time. |
| Parquet | A file format for tables that stores column after column, compressed and fast to read in parts. |
| Pull request (PR) | A request to bring a branch into `main`. It is reviewed and passes CI. |
| Registry | A dictionary from a name to an implementation, so a model or provider is chosen by a setting. |
| RQ | A Python library for a job queue: the server puts a job in Redis and a separate worker runs it. |
| Runner | A machine that runs CI jobs. Usually GitHub's, but it can be ours. |
| Session | One conversation with the database, opened for a request and closed at its end. |
| Sprint | A two-week work cycle, with planning at the start and a demo at the end. |
| Token (LLM) | The unit of text that language models count and charge by. Not the login token. |
| VPN | An encrypted connection that puts your computer on the university's network. |
