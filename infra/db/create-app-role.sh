#!/bin/sh
# Creates the app's login role (POSTGRES_APP_USER) and makes it the owner of the database
# and of every table, sequence and view in public, so the app runs its own migrations
# without the superuser. Postgres runs this from /docker-entrypoint-initdb.d on an empty
# volume; on an existing database run it by hand (infra/README.md). Safe to run again.
#
# No `set -eu`: the entrypoint sources this file when it is not executable, and the
# options would stay on for the rest of the entrypoint.

: "${POSTGRES_APP_USER:?POSTGRES_APP_USER must be set}"
: "${POSTGRES_APP_PASSWORD:?POSTGRES_APP_PASSWORD must be set}"

# \getenv, not -v on the command line, keeps the password out of the process list.
psql -v ON_ERROR_STOP=1 -q --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv app_user POSTGRES_APP_USER
\getenv app_password POSTGRES_APP_PASSWORD
\getenv db_name POSTGRES_DB

SELECT format('CREATE ROLE %I', :'app_user')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'app_user')
\gexec

-- The server logs the text of a statement that fails, which here holds the password.
SET log_min_error_statement = panic;
ALTER ROLE :"app_user" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'app_password';
RESET log_min_error_statement;

-- Since Postgres 15, public is owned by pg_database_owner, so the database owner may
-- create tables there.
ALTER DATABASE :"db_name" OWNER TO :"app_user";

-- REASSIGN OWNED BY the bootstrap superuser fails (its objects are required by the
-- database system), so each object is changed on its own. A sequence that belongs to a
-- column follows its table and cannot be changed directly.
SELECT format(
    'ALTER %s public.%I OWNER TO %I',
    CASE c.relkind WHEN 'v' THEN 'VIEW' WHEN 'm' THEN 'MATERIALIZED VIEW'
        WHEN 'S' THEN 'SEQUENCE' ELSE 'TABLE' END,
    c.relname,
    :'app_user'
)
FROM pg_class AS c
WHERE c.relnamespace = 'public'::regnamespace
    AND c.relkind IN ('r', 'p', 'v', 'm', 'S')
    AND c.relowner <> quote_ident(:'app_user')::regrole
    AND NOT (c.relkind = 'S' AND EXISTS (
        SELECT FROM pg_depend AS d
        WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid AND d.deptype IN ('a', 'i')
    ))
\gexec
SQL
