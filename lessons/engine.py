"""Isolated SQL practice engine.

Learner SQL runs against a fresh in-memory SQLite database seeded with the
School Database. Application tables are never reachable from this engine, and
queries are limited to read-only statements.
"""

from __future__ import annotations

import sqlite3
import time
from typing import NamedTuple

MAXIMUM_ROWS = 200
MAXIMUM_SECONDS = 1.0
MAXIMUM_STEPS = 1_000_000
MAXIMUM_SQL_LENGTH = 5000

BLANK_SQL_MESSAGE = "Please enter a SQL statement."
TOO_LONG_SQL_MESSAGE = "SQL query is too long."
NON_SELECT_SQL_MESSAGE = "Only SELECT queries are allowed in the SQL playground."
MULTIPLE_STATEMENTS_MESSAGE = "Run one SQL statement at a time."
READ_ONLY_DENIED_MESSAGE = "This query is not allowed. Use a read-only SQL statement."

TABLE_NAMES = ("students", "courses", "enrollments")

STUDENTS = (
    (1, "Alice", "Smith", "alice@example.com", 2024),
    (2, "Bob", "Jones", "bob@example.com", 2023),
    (3, "Charlie", "Brown", "charlie@example.com", 2024),
    (4, "Diana", "Miller", "diana@example.com", 2022),
    (5, "Ethan", "Davis", "ethan@example.com", 2024),
    (6, "Fiona", "Clark", "fiona@example.com", 2023),
)

COURSES = (
    (1, "Database Fundamentals", 3),
    (2, "Web Development", 3),
    (3, "Statistics", 2),
    (4, "Data Structures", 4),
    (5, "Operating Systems", 3),
)

ENROLLMENTS = (
    (1, 1, 1, "A"),
    (2, 1, 2, "B"),
    (3, 2, 1, "A"),
    (4, 2, 3, "B"),
    (5, 3, 2, "A"),
    (6, 3, 4, "B"),
    (7, 4, 1, "B"),
    (8, 5, 4, "A"),
)


class QueryError(Exception):
    """Raised when a learner query cannot be executed."""


class QueryTimeout(QueryError):
    """Raised when a query exceeds the practice engine limits."""


class QueryResult(NamedTuple):
    """Hold the columns and rows from one learner query."""

    columns: list[str]
    rows: list[tuple]
    truncated: bool = False


def _build_connection() -> sqlite3.Connection:
    """Create and seed an isolated in-memory SQLite database."""
    connection = sqlite3.connect(":memory:")
    connection.executescript(
        """
        CREATE TABLE students (
            student_id INTEGER PRIMARY KEY,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            email TEXT NOT NULL,
            enrollment_year INTEGER NOT NULL
        );
        CREATE TABLE courses (
            course_id INTEGER PRIMARY KEY,
            course_name TEXT NOT NULL,
            credits INTEGER NOT NULL
        );
        CREATE TABLE enrollments (
            enrollment_id INTEGER PRIMARY KEY,
            student_id INTEGER NOT NULL REFERENCES students(student_id),
            course_id INTEGER NOT NULL REFERENCES courses(course_id),
            grade TEXT NOT NULL
        );
        """
    )
    connection.executemany("INSERT INTO students VALUES (?, ?, ?, ?, ?)", STUDENTS)
    connection.executemany("INSERT INTO courses VALUES (?, ?, ?)", COURSES)
    connection.executemany("INSERT INTO enrollments VALUES (?, ?, ?, ?)", ENROLLMENTS)
    connection.commit()
    return connection


def schema_tables() -> list[dict]:
    """Return the practice tables, their columns, and a few sample rows."""
    connection = _build_connection()
    try:
        tables = []
        for table_name in TABLE_NAMES:
            table_info = connection.execute(
                f'PRAGMA table_info("{table_name}")'
            ).fetchall()
            columns = [row[1] for row in table_info]
            rows = connection.execute(
                f'SELECT * FROM "{table_name}" LIMIT 5'
            ).fetchall()
            tables.append({"name": table_name, "columns": columns, "rows": rows})
        return tables
    finally:
        connection.close()


_ALLOWED_ACTIONS = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
}
if hasattr(sqlite3, "SQLITE_RECURSIVE"):
    _ALLOWED_ACTIONS.add(sqlite3.SQLITE_RECURSIVE)

_ALLOWED_FUNCTIONS = frozenset(
    {
        "abs",
        "avg",
        "coalesce",
        "count",
        "glob",
        "group_concat",
        "ifnull",
        "instr",
        "length",
        "like",
        "lower",
        "ltrim",
        "max",
        "min",
        "nullif",
        "printf",
        "replace",
        "round",
        "rtrim",
        "substr",
        "sum",
        "total",
        "trim",
        "typeof",
        "upper",
    }
)

_DENIED_ACTIONS = frozenset(
    {
        sqlite3.SQLITE_ATTACH,
        sqlite3.SQLITE_DETACH,
    }
)


def _authorizer(action, arg1, arg2, dbname, trigger):
    """Allow only the read-only SQLite actions and functions."""
    if action in _DENIED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        name = (arg2 or "").lower()
        return sqlite3.SQLITE_OK if name in _ALLOWED_FUNCTIONS else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK if action in _ALLOWED_ACTIONS else sqlite3.SQLITE_DENY


def _copy_quoted(sql, index, quote, output):
    """Copy one quoted character and return the next index and quote state."""
    char = sql[index]
    following = sql[index + 1] if index + 1 < len(sql) else ""
    closing = "]" if quote == "[" else quote
    output.append(char)
    if char == closing:
        if following == closing:
            output.append(following)
            return index + 2, quote
        return index + 1, None
    return index + 1, quote


def _copy_block_comment(sql, index, block_depth, output):
    """Blank one block comment character and return the next index and depth."""
    char = sql[index]
    following = sql[index + 1] if index + 1 < len(sql) else ""
    if char == "/" and following == "*":
        output.extend("  ")
        return index + 2, block_depth + 1
    if char == "*" and following == "/":
        output.extend("  ")
        return index + 2, block_depth - 1
    output.append("\n" if char in "\r\n" else " ")
    return index + 1, block_depth


def _blank_line_comment(sql, index, output):
    """Blank one line comment and return the index after it."""
    output.extend("  ")
    index += 2
    while index < len(sql) and sql[index] not in "\r\n":
        output.append(" ")
        index += 1
    return index


def _sql_code(sql: str) -> str:
    """Blank comments while preserving literals, identifiers, and positions."""
    output = []
    index = 0
    block_depth = 0
    quote = None
    while index < len(sql):
        char = sql[index]
        following = sql[index + 1] if index + 1 < len(sql) else ""

        if quote is not None:
            index, quote = _copy_quoted(sql, index, quote, output)
            continue

        if block_depth:
            index, block_depth = _copy_block_comment(sql, index, block_depth, output)
            continue

        if char == "-" and following == "-":
            index = _blank_line_comment(sql, index, output)
            continue
        if char == "/" and following == "*":
            block_depth = 1
            output.extend("  ")
            index += 2
            continue
        if char in ("'", '"', "`", "["):
            quote = char
        output.append(char)
        index += 1
    return "".join(output)


def _skip_quoted(code: str, index: int, quote: str) -> int:
    """Return the index after a quoted or bracketed identifier."""
    closing = "]" if quote == "[" else quote
    index += 1
    while index < len(code):
        if code[index] == closing:
            if index + 1 < len(code) and code[index + 1] == closing:
                index += 2
                continue
            return index + 1
        index += 1
    return index


def _has_multiple_statements(sql: str, code: str) -> bool:
    """Return whether the SQL holds more than one statement."""
    index = 0
    while index < len(code):
        char = code[index]
        if char in ("'", '"', "`", "["):
            index = _skip_quoted(code, index, char)
            continue
        if (
            char == ";"
            and sqlite3.complete_statement(sql[: index + 1].replace("\r", "\n"))
            and code[index + 1 :].strip()
        ):
            return True
        index += 1
    return False


def _first_keyword(code: str) -> str:
    """Return the first SQL keyword in lowercase."""
    text = code.strip()
    if not text:
        return ""
    return text.split(None, 1)[0].lower()


def validate_read_only_sql(sql: str) -> None:
    """Check that learner SQL is one bounded, read-only statement."""
    text = (sql or "").strip()
    if not text:
        raise QueryError(BLANK_SQL_MESSAGE)
    if len(text) > MAXIMUM_SQL_LENGTH:
        raise QueryError(TOO_LONG_SQL_MESSAGE)

    code = _sql_code(text)
    if not code.strip():
        raise QueryError(BLANK_SQL_MESSAGE)
    if _first_keyword(code) not in {"select", "with"}:
        raise QueryError(NON_SELECT_SQL_MESSAGE)
    if _has_multiple_statements(text, code):
        raise QueryError(MULTIPLE_STATEMENTS_MESSAGE)


def _execute_guarded_query(connection, text):
    """Run one guarded query and return its columns and rows."""
    connection.execute("PRAGMA query_only = ON")
    connection.set_authorizer(_authorizer)
    started = time.monotonic()
    steps = 0
    timed_out = False

    def guard():
        """Stop the query when it exceeds the time or step limit."""
        nonlocal steps, timed_out
        steps += 1
        if time.monotonic() - started > MAXIMUM_SECONDS or steps > MAXIMUM_STEPS:
            timed_out = True
            return 1
        return 0

    # The progress handler runs between SQLite VM steps, so it cannot stop
    # work performed inside a single C-level function call. The authorizer's
    # function allowlist is what keeps expensive helpers (readfile,
    # writefile, randomblob, zeroblob, and future additions) unreachable.
    connection.set_progress_handler(guard, 1000)

    try:
        cursor = connection.execute(text)
        columns = [item[0] for item in (cursor.description or [])]
        rows = cursor.fetchmany(MAXIMUM_ROWS + 1)
    except sqlite3.OperationalError as exception:
        if timed_out:
            raise QueryTimeout(
                "This query took too long. Try a simpler query."
            ) from exception
        raise QueryError(f"SQL error: {exception}") from exception
    except (sqlite3.ProgrammingError, sqlite3.Warning) as exception:
        raise QueryError("Run one SQL statement at a time.") from exception
    except sqlite3.DatabaseError as exception:
        if "not authorized" in str(exception).lower():
            raise QueryError(READ_ONLY_DENIED_MESSAGE) from exception
        raise QueryError(f"SQL error: {exception}") from exception
    except sqlite3.Error as exception:
        raise QueryError(f"SQL error: {exception}") from exception
    return columns, rows


def run_query(sql: str) -> QueryResult:
    """Run one read-only practice query and return its result."""
    text = (sql or "").strip()
    validate_read_only_sql(text)

    connection = _build_connection()
    try:
        columns, rows = _execute_guarded_query(connection, text)
    finally:
        connection.close()

    truncated = len(rows) > MAXIMUM_ROWS
    if truncated:
        rows = rows[:MAXIMUM_ROWS]
    return QueryResult(columns, [tuple(row) for row in rows], truncated)


def _normalize_cell(value):
    """Convert a result cell to a comparable value."""
    if value is None:
        return ("none", 0.0)
    if isinstance(value, bool):
        return ("num", float(value))
    if isinstance(value, (int, float)):
        return ("num", round(float(value), 6))
    return ("str", str(value))


def results_match(actual: QueryResult, expected: QueryResult, ordered: bool) -> bool:
    """Compare learner results with the lesson reference result."""
    if len(actual.columns) != len(expected.columns):
        return False
    if len(actual.rows) != len(expected.rows):
        return False

    actual_rows = [
        tuple(_normalize_cell(value) for value in row) for row in actual.rows
    ]
    expected_rows = [
        tuple(_normalize_cell(value) for value in row) for row in expected.rows
    ]
    if ordered:
        return actual_rows == expected_rows
    return sorted(actual_rows) == sorted(expected_rows)
