import os
import argparse
from typing import List, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from dotenv import load_dotenv  # load environment variables from .env
import re  # regex for robust INSERT detection

# Function-level comments are in English as requested.


def load_postgres_url(cli_url: Optional[str]) -> str:
    """Resolve PostgreSQL connection URL.

    Priority:
    1) Use the URL passed via --postgres if provided.
    2) Load BackEnd/.env (this file's directory) and process env variable DATABASE_URL directly.
    3) Fallback to importing settings (which also reads BackEnd/.env) if needed.
    """
    if cli_url:
        return cli_url

    # Load .env from BackEnd directory to ensure DATABASE_URL/SECRET_KEY are present
    backend_env = os.path.join(os.path.dirname(__file__), ".env")
    load_dotenv(backend_env)  # do not override existing env by default
    # Also load a generic .env from CWD if present (harmless fallback)
    load_dotenv()

    # Prefer raw environment variable to avoid strict pydantic validation failures
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        return env_url

    # Fallback to settings import (expects SECRET_KEY etc. to be available after load_dotenv)
    try:
        from settings import settings  # type: ignore
        if not settings.DATABASE_URL:
            raise RuntimeError("DATABASE_URL is empty in settings.")
        return settings.DATABASE_URL
    except Exception as e:
        raise RuntimeError(
            "PostgreSQL URL not provided and failed to load from settings. "
            "Use --postgres to pass a full DATABASE_URL."
        ) from e


def create_pg_engine(pg_url: str) -> Engine:
    """Create SQLAlchemy Engine for PostgreSQL using the given URL."""
    # We rely on URL parameters for sslmode/connect_timeout as configured in your .env
    return create_engine(pg_url, pool_pre_ping=True, future=True)


def split_sql_postgres(sql_text: str) -> List[str]:
    """Split a SQL script into individual statements for PostgreSQL.

    This splitter respects:
    - Single-quoted string literals '...'
    - Dollar-quoted blocks $tag$ ... $tag$ used by PostgreSQL functions

    It attempts to avoid splitting on semicolons that are inside strings or dollar-quoted bodies.
    """
    statements: List[str] = []
    buf: List[str] = []

    # Normalize UTF-8 BOM at the file start
    if sql_text.startswith("\ufeff"):
        sql_text = sql_text.lstrip("\ufeff")

    in_single = False
    in_dollar = False
    dollar_tag = ""

    i = 0
    n = len(sql_text)
    while i < n:
        ch = sql_text[i]
        buf.append(ch)

        # Handle entering/exiting dollar-quoted block
        if not in_single:
            if ch == "$":
                # Attempt to parse a $tag$ opener/closer
                j = i + 1
                tag = "$"
                while j < n and (sql_text[j].isalnum() or sql_text[j] == "_"):
                    tag += sql_text[j]
                    j += 1
                if j < n and sql_text[j] == "$":
                    tag += "$"
                    if not in_dollar:
                        # Opening a dollar-quoted block
                        in_dollar = True
                        dollar_tag = tag
                    else:
                        # Possibly closing current dollar-quoted block
                        # Check if tag matches current dollar_tag
                        if sql_text[i : j + 1] == dollar_tag:
                            in_dollar = False
                            dollar_tag = ""
                    # Advance past the tag we just consumed
                    for k in range(i + 1, j + 1):
                        buf.append(sql_text[k])
                    i = j
                    i += 1
                    continue
        # Handle single-quoted strings (do not process inside dollar-quoted)
        if not in_dollar:
            if ch == "'":
                # Toggle single-quote state if not an escaped quote
                # Handle doubled single quotes inside literals: ''
                if in_single:
                    # If next char is another single quote, it's an escaped quote
                    if i + 1 < n and sql_text[i + 1] == "'":
                        # Add the escape char and advance
                        buf.append("'")
                        i += 2
                        continue
                    else:
                        in_single = False
                else:
                    in_single = True
        # Split on semicolon when not inside any string/dollar block
        if ch == ";" and not in_single and not in_dollar:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        i += 1

    # Remainder
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)

    return statements


def _should_skip_sqlite_specific(up: str) -> bool:
    """Return True if the statement is SQLite-specific and should be skipped for PostgreSQL."""
    return (
        up.startswith("PRAGMA")
        or up.startswith("BEGIN")
        or up.startswith("COMMIT")
        or up.startswith("END")
        or up.startswith("VACUUM")
        or "SQLITE_SEQUENCE" in up
    )


def _strip_leading_sql_comments(sql: str) -> str:
    """Strip leading SQL comments (single-line -- and multi-line /* */) before parsing.

    This helps correctly detect the real statement prefix like CREATE TABLE even when
    the statement starts with comments or doc headers.
    """
    i = 0
    n = len(sql)
    # Normalize BOM if present
    if sql.startswith("\ufeff"):
        sql = sql.lstrip("\ufeff")
    while i < n:
        # Skip whitespace
        while i < n and sql[i].isspace():
            i += 1
        if i + 1 < n and sql[i] == '-' and sql[i + 1] == '-':
            # Single-line comment till end of line
            i += 2
            while i < n and sql[i] not in ('\n', '\r'):
                i += 1
            continue
        if i + 1 < n and sql[i] == '/' and sql[i + 1] == '*':
            # Multi-line comment
            i += 2
            while i + 1 < n and not (sql[i] == '*' and sql[i + 1] == '/'):
                i += 1
            i = i + 2 if i + 1 < n else n
            continue
        break
    return sql[i:]


def execute_sql_file(pg_engine: Engine, sql_file_path: str, stop_on_error: bool = True) -> int:
    """Execute a .sql file on PostgreSQL statement-by-statement.

    - Uses a PostgreSQL-aware splitter to respect dollar-quoted blocks and strings.
    - Commits after each successful statement to avoid issues with nested BEGIN/COMMIT in dumps.
    - Skips SQLite-specific statements, and by default executes INSERT and CREATE TABLE.

    Returns the number of executed statements.
    """
    if not os.path.exists(sql_file_path):
        raise FileNotFoundError(f"SQL file not found: {sql_file_path}")

    with open(sql_file_path, "r", encoding="utf-8", errors="ignore") as f:
        sql_text = f.read()

    # Normalize BOM before splitting to ensure proper prefix detection
    if sql_text.startswith("\ufeff"):
        sql_text = sql_text.lstrip("\ufeff")

    statements = split_sql_postgres(sql_text)

    executed = 0
    with pg_engine.connect() as conn:
        for idx, stmt in enumerate(statements, start=1):
            s = stmt.strip()
            if not s:
                continue
            # Extra guard: strip BOM at statement-level
            if s.startswith("\ufeff"):
                s = s.lstrip("\ufeff")
            # New: strip leading SQL comments before prefix detection
            s_core = _strip_leading_sql_comments(s)
            up = s_core.lstrip().upper()
            # Ignore SQLite dump specific statements and system tables
            if _should_skip_sqlite_specific(up):
                continue
            # Execute only safe DDL/DML: CREATE TABLE, CREATE INDEX and INSERT INTO
            if not (
                up.startswith("INSERT INTO")
                or up.startswith("CREATE TABLE")
                or up.startswith("CREATE INDEX")
                or up.startswith("ALTER TABLE")  # allow RLS enabling, FK, etc.
                or up.startswith("CREATE POLICY") # allow RLS policies
                or up.startswith("GRANT")         # allow permission grants
            ):
                continue
            try:
                conn.exec_driver_sql(s)
                conn.commit()
                executed += 1
                if executed % 100 == 0:
                    print(f"Executed {executed} statements...")
            except Exception as e:
                if stop_on_error:
                    raise RuntimeError(f"Error executing statement #{idx}: {e}\nStatement snippet:\n{s[:4000]}") from e
                else:
                    print(f"Error executing statement #{idx}: {e}")
                    print("Statement was:\n", s[:4000], "\n")
                    try:
                        # Rollback current failed transaction before continuing
                        conn.rollback()
                    except Exception:
                        pass
                    # Try to continue on next statement
                    continue
    return executed


def ensure_schema(pg_engine: Engine) -> None:
    """Create database tables based on SQLAlchemy ORM models if they don't exist.

    Note: This function imports models, which may pull in application settings. Prefer
    using apply_schema_sql() in this script to avoid tight coupling when running migrations.
    """
    from models import Base  # type: ignore
    Base.metadata.create_all(bind=pg_engine)


def _stream_execute_inserts_for_table(pg_engine: Engine, sql_file_path: str, table: str, stop_on_error: bool = True, progress_every: int = 1000) -> int:
    """Stream through a large SQLite dump and execute only INSERTs for a specific table.

    This version uses a regex to match INSERT INTO statements that may include
    optional schema prefixes and quoted identifiers around the table name.
    It handles common SQLite dump formats like:
      - INSERT INTO users VALUES(...);
      - INSERT INTO "users" VALUES(...);
      - INSERT INTO 'users' VALUES(...);
      - INSERT INTO main.users VALUES(...);
    """
    if not os.path.exists(sql_file_path):
        raise FileNotFoundError(f"SQL file not found: {sql_file_path}")

    executed = 0
    collecting = False
    current: List[str] = []
    # Regex: start, optional spaces, INSERT INTO, optional schema., optional quote, table, optional quote, word boundary
    pattern = re.compile(r"^\s*INSERT\s+INTO\s+(?:[\w]+\.)?[`\"'\[]?" + re.escape(table) + r"[`\"'\]]?\b", re.IGNORECASE)

    with pg_engine.connect() as conn:
        with open(sql_file_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                stripped = line.lstrip()
                # Normalize BOM at the very beginning of the file/line
                if stripped.startswith("\ufeff"):
                    stripped = stripped.lstrip("\ufeff")
                up = stripped.upper()
                if not collecting and _should_skip_sqlite_specific(up):
                    continue

                if not collecting:
                    if pattern.match(stripped):
                        collecting = True
                        current = [stripped]
                        if ";" in stripped:
                            stmt = "".join(current).strip()
                            current = []
                            collecting = False
                            if not stmt:
                                continue
                            try:
                                conn.exec_driver_sql(stmt)
                                conn.commit()
                                executed += 1
                                if executed % progress_every == 0:
                                    print(f"[{table}] Executed {executed} inserts...")
                            except Exception as e:
                                if stop_on_error:
                                    raise RuntimeError(
                                        f"Error executing INSERT into {table}: {e}\nStatement snippet:\n{stmt[:4000]}"
                                    ) from e
                                else:
                                    print(f"Error executing INSERT into {table}: {e}")
                                    print("Statement was:\n", stmt[:4000], "\n")
                                    try:
                                        # Rollback failed transaction before continuing
                                        conn.rollback()
                                    except Exception:
                                        pass
                                    continue
                    else:
                        continue
                else:
                    current.append(line)
                    if ";" in line:
                        stmt = "".join(current).strip()
                        current = []
                        collecting = False
                        if not stmt:
                            continue
                        # Validate it's still for the intended table (defensive)
                        if not pattern.match(stmt):
                            continue
                        try:
                            conn.exec_driver_sql(stmt)
                            conn.commit()
                            executed += 1
                            if executed % progress_every == 0:
                                print(f"[{table}] Executed {executed} inserts...")
                        except Exception as e:
                            if stop_on_error:
                                raise RuntimeError(
                                    f"Error executing INSERT into {table}: {e}\nStatement snippet:\n{stmt[:4000]}"
                                ) from e
                            else:
                                print(f"Error executing INSERT into {table}: {e}")
                                print("Statement was:\n", stmt[:4000], "\n")
                                try:
                                    # Rollback failed transaction before continuing
                                    conn.rollback()
                                except Exception:
                                    pass
                                continue
    return executed


def reset_pg_sequences(pg_engine: Engine) -> None:
    """Reset PostgreSQL sequences for tables with integer primary keys to max(id).

    This ensures future inserts continue auto-incrementing correctly after a bulk import.
    """
    sequence_specs = [
        ("users", "id"),
        ("movies", "movie_id"),
        ("comments", "id"),
        ("interactions", "id"),
        ("comment_likes", "id"),  # NEW: reset sequence for comment_likes
    ]
    with pg_engine.begin() as conn:
        for table, pk in sequence_specs:
            try:
                # Build a safe setval statement that works even if table is empty
                stmt = text(
                    "SELECT setval(pg_get_serial_sequence(:tbl, :pk), COALESCE((SELECT MAX(" + pk + ") FROM " + table + "), 1), true)"
                )
                conn.execute(stmt, {"tbl": table, "pk": pk})
            except Exception as e:
                # Non-fatal: some environments might not have sequences (e.g., manually created without serial)
                print(f"Warning: failed to reset sequence for {table}.{pk}: {e}")


def apply_schema_sql(pg_engine: Engine, continue_on_error: bool) -> int:
    """Apply the schema from supabase/migrations/create_initial_tables.sql to PostgreSQL.

    This avoids importing application models/settings and ensures tables exist with IF NOT EXISTS semantics.
    Returns the number of executed DDL statements.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    schema_sql = os.path.join(repo_root, "supabase", "migrations", "create_initial_tables.sql")
    if not os.path.exists(schema_sql):
        raise FileNotFoundError(f"Schema SQL not found: {schema_sql}")
    print(f"Applying schema from: {schema_sql}")
    return execute_sql_file(pg_engine, schema_sql, stop_on_error=not continue_on_error)


def main() -> None:
    """CLI entry for applying a SQL file to your PostgreSQL database.

    Examples:
      - Generic SQL (PostgreSQL dialect):
        python BackEnd/apply_sql_to_postgres.py --sql "C:\\path\\to\\file.sql"
      - SQLite dump optimized import (huge files):
        python BackEnd/apply_sql_to_postgres.py --sql "...dump.sql" --sqlite_dump
      - Provide explicit DATABASE_URL:
        python BackEnd/apply_sql_to_postgres.py --sql "...dump.sql" --sqlite_dump --postgres "postgresql+psycopg2://..."
    """
    parser = argparse.ArgumentParser(description="Apply a .sql file to PostgreSQL (Supabase)")
    parser.add_argument("--sql", required=True, help="Absolute or relative path to the .sql file")
    parser.add_argument("--postgres", required=False, help="PostgreSQL DATABASE_URL. If omitted, read from BackEnd/.env via settings.py")
    parser.add_argument("--continue_on_error", action="store_true", help="Continue on error instead of aborting at first failure")
    parser.add_argument("--sqlite_dump", action="store_true", help="Treat the input file as a SQLite dump and stream INSERTs by table order")
    args = parser.parse_args()

    sql_path = args.sql
    if not os.path.isabs(sql_path):
        # Resolve relative to project root
        sql_path = os.path.abspath(sql_path)

    pg_url = load_postgres_url(args.postgres)
    print(f"Using PostgreSQL: {pg_url}")
    print(f"Executing SQL file: {sql_path}")

    engine = create_pg_engine(pg_url)

    if args.sqlite_dump:
        # Ensure schema exists before inserting data from SQL dump by applying schema SQL (avoids importing settings/models)
        try:
            applied = apply_schema_sql(engine, continue_on_error=args.continue_on_error)
            print(f"Applied schema statements: {applied}")
        except Exception as e:
            print(f"Warning: failed to apply schema SQL automatically: {e}")
            print("Proceeding with data import; ensure tables exist beforehand.")
        total = 0
        # Execute in a dependency-safe order: users & movies first, then comments & interactions & likes
        for table in ["users", "movies", "comments", "interactions", "comment_likes"]:
            count = _stream_execute_inserts_for_table(engine, sql_path, table, stop_on_error=not args.continue_on_error)
            print(f"Table {table}: inserted {count} rows.")
            total += count
        # Reset sequences so future inserts continue correctly
        reset_pg_sequences(engine)
        print(f"Done. Inserted total {total} rows across 5 tables (SQLite dump mode).")
    else:
        # Generic mode: attempt to ensure schema via schema SQL, then execute CREATE TABLE and INSERT only
        try:
            applied = apply_schema_sql(engine, continue_on_error=args.continue_on_error)
            print(f"Applied schema statements: {applied}")
        except Exception as e:
            print(f"Warning: failed to apply schema SQL automatically: {e}")
            print("Proceeding with data execution only.")
        total = execute_sql_file(engine, sql_path, stop_on_error=not args.continue_on_error)
        reset_pg_sequences(engine)
        print(f"Done. Executed {total} SQL statements successfully.")


if __name__ == "__main__":
    main()