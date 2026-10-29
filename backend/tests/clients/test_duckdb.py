from src.clients import duckdb as duckdb_client


def test_connection_pins_session_to_utc() -> None:
    # DuckDB otherwise defaults to the host OS's own timezone, which would make a
    # timezone-naive timestamp parse differently depending on which machine ingests
    # the same file.
    with duckdb_client.connection() as conn:
        row = conn.execute("SELECT current_setting('TimeZone')").fetchone()

    assert row is not None
    assert row[0] == "UTC"


def test_quote_literal_escapes_single_quotes() -> None:
    assert duckdb_client.quote_literal("O'Brien") == "'O''Brien'"
