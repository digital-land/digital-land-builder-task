import csv
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

import pandas as pd
import pytest

from load_performance import fetch_issue_data

# Header written by src/concat-issues.py
ISSUE_FIELDS = [
    "resource",
    "pipeline",
    "row-number",
    "field",
    "issue-type",
    "value",
    "message",
    "dataset",
    "entry-number",
    "line-number",
    "entity",
]

EXPECTED_COLUMNS = [
    "count_issues",
    "date",
    "issue_type",
    "severity",
    "responsibility",
    "dataset",
    "resource",
    "field",
]

GROUP_KEYS = ["dataset", "resource", "issue_type", "field"]

# The query fetch_issue_data ran against the SQLite issue table before the
# switch to DuckDB. Kept here to prove the new output is identical.
ORIGINAL_SQL = """
    select
    count(*) as count_issues, strftime('%d-%m-%Y', 'now') as date,
    i.issue_type as issue_type, it.severity, it.responsibility, i.dataset, i.resource, i.field
    from issue i
    inner join resource r on i.resource = r.resource
    inner join issue_type it on i.issue_type = it.issue_type
    where r.end_date = ''
    group by i.dataset,i.resource,i.issue_type,i.field
"""

RESOURCES = [
    # resource, end_date
    ("res-live-1", ""),
    ("res-live-2", ""),
    ("res-ended", "2026-01-01"),
]

ISSUE_TYPES = [
    # issue_type, severity, responsibility
    ("invalid-date", "error", "external"),
    ("missing-value", "warning", "external"),
    ("patch", "info", "internal"),
]


def _issue(resource, issue_type, field="", dataset="conservation-area", **extra):
    row = {name: "" for name in ISSUE_FIELDS}
    row.update(
        {
            "resource": resource,
            "pipeline": dataset,
            "issue-type": issue_type,
            "field": field,
            "dataset": dataset,
        }
    )
    row.update(extra)
    return row


def _write_issue_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, ISSUE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return str(path)


def _create_db(path, issue_rows=()):
    """Build a cut-down digital-land.sqlite3.

    Column names use underscores and blank text stays '' (not NULL), as
    digital-land-python's SqlitePackage does when it loads the CSVs.
    The issue table is only needed by the parity test.
    """
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("create table resource (resource TEXT PRIMARY KEY, end_date TEXT)")
        conn.execute(
            "create table issue_type (issue_type TEXT PRIMARY KEY, severity TEXT, responsibility TEXT)"
        )
        conn.executemany("insert into resource values (?, ?)", RESOURCES)
        conn.executemany("insert into issue_type values (?, ?, ?)", ISSUE_TYPES)

        columns = [name.replace("-", "_") for name in ISSUE_FIELDS]
        conn.execute(f"create table issue ({', '.join(c + ' TEXT' for c in columns)})")
        conn.executemany(
            f"insert into issue values ({', '.join('?' for _ in columns)})",
            [[row[name] for name in ISSUE_FIELDS] for row in issue_rows],
        )
        conn.commit()
    return str(path)


def _sorted(df):
    return df.sort_values(GROUP_KEYS).reset_index(drop=True)


@pytest.fixture
def db_path(tmp_path):
    return _create_db(tmp_path / "digital-land.sqlite3")


@pytest.fixture
def issue_csv(tmp_path):
    def write(rows):
        return _write_issue_csv(tmp_path / "issues" / "issue.csv", rows)

    return write


def test_returns_expected_columns_in_order(db_path, issue_csv):
    path = issue_csv([_issue("res-live-1", "invalid-date", field="start-date")])

    result = fetch_issue_data(db_path, path)

    assert list(result.columns) == EXPECTED_COLUMNS


def test_counts_issues_per_dataset_resource_type_and_field(db_path, issue_csv):
    path = issue_csv(
        [
            _issue("res-live-1", "invalid-date", field="start-date"),
            _issue("res-live-1", "invalid-date", field="start-date"),
            _issue("res-live-1", "invalid-date", field="end-date"),
            _issue("res-live-1", "missing-value", field="start-date"),
            _issue("res-live-2", "invalid-date", field="start-date"),
        ]
    )

    result = _sorted(fetch_issue_data(db_path, path))

    counts = {
        (row.resource, row.issue_type, row.field): row.count_issues
        for row in result.itertuples()
    }
    assert counts == {
        ("res-live-1", "invalid-date", "end-date"): 1,
        ("res-live-1", "invalid-date", "start-date"): 2,
        ("res-live-1", "missing-value", "start-date"): 1,
        ("res-live-2", "invalid-date", "start-date"): 1,
    }


def test_same_resource_in_two_datasets_is_counted_separately(db_path, issue_csv):
    path = issue_csv(
        [
            _issue("res-live-1", "invalid-date", field="start-date", dataset="tree"),
            _issue(
                "res-live-1",
                "invalid-date",
                field="start-date",
                dataset="tree-preservation-zone",
            ),
        ]
    )

    result = fetch_issue_data(db_path, path)

    assert sorted(result["dataset"]) == ["tree", "tree-preservation-zone"]
    assert list(result["count_issues"]) == [1, 1]


def test_count_issues_is_an_integer(db_path, issue_csv):
    path = issue_csv([_issue("res-live-1", "invalid-date")])

    result = fetch_issue_data(db_path, path)

    assert pd.api.types.is_integer_dtype(result["count_issues"])


def test_issues_for_ended_resources_are_excluded(db_path, issue_csv):
    path = issue_csv(
        [
            _issue("res-live-1", "invalid-date"),
            _issue("res-ended", "invalid-date"),
        ]
    )

    result = fetch_issue_data(db_path, path)

    assert list(result["resource"]) == ["res-live-1"]


def test_issues_for_unknown_resources_are_excluded(db_path, issue_csv):
    path = issue_csv(
        [
            _issue("res-live-1", "invalid-date"),
            _issue("res-not-in-collection", "invalid-date"),
        ]
    )

    result = fetch_issue_data(db_path, path)

    assert list(result["resource"]) == ["res-live-1"]


def test_issues_with_unknown_issue_type_are_excluded(db_path, issue_csv):
    path = issue_csv(
        [
            _issue("res-live-1", "invalid-date"),
            _issue("res-live-1", "not-in-specification"),
        ]
    )

    result = fetch_issue_data(db_path, path)

    assert list(result["issue_type"]) == ["invalid-date"]


def test_severity_and_responsibility_come_from_issue_type(db_path, issue_csv):
    path = issue_csv(
        [
            _issue("res-live-1", "invalid-date"),
            _issue("res-live-1", "patch"),
        ]
    )

    result = fetch_issue_data(db_path, path).set_index("issue_type")

    assert result.loc["invalid-date", "severity"] == "error"
    assert result.loc["invalid-date", "responsibility"] == "external"
    assert result.loc["patch", "severity"] == "info"
    assert result.loc["patch", "responsibility"] == "internal"


def test_blank_field_is_returned_as_empty_string_not_null(db_path, issue_csv):
    # SQLite kept '' for blank text, so downstream tables expect '' here.
    # DuckDB's read_csv reads blanks as NULL unless the query handles it.
    path = issue_csv(
        [
            _issue("res-live-1", "missing-value", field=""),
            _issue("res-live-1", "missing-value", field=""),
        ]
    )

    result = fetch_issue_data(db_path, path)

    assert len(result) == 1
    assert result.loc[0, "field"] == ""
    assert result.loc[0, "count_issues"] == 2
    assert not result.isna().any().any()


def test_date_is_todays_utc_date(db_path, issue_csv):
    path = issue_csv([_issue("res-live-1", "invalid-date")])

    before = datetime.now(timezone.utc).strftime("%d-%m-%Y")
    result = fetch_issue_data(db_path, path)
    after = datetime.now(timezone.utc).strftime("%d-%m-%Y")

    # before/after guards against the test running across midnight
    assert result.loc[0, "date"] in {before, after}


def test_values_with_commas_quotes_and_newlines_are_parsed(db_path, issue_csv):
    # value and message are free text from the source data
    path = issue_csv(
        [
            _issue(
                "res-live-1",
                "invalid-date",
                field="start-date",
                value='31/02/2026, "approx"',
                message="line one\nline two, with a comma",
            ),
            _issue(
                "res-live-1", "invalid-date", field="start-date", value="2026-13-01"
            ),
        ]
    )

    result = fetch_issue_data(db_path, path)

    assert len(result) == 1
    assert result.loc[0, "count_issues"] == 2


def test_header_only_csv_returns_empty_frame_with_columns(db_path, issue_csv):
    path = issue_csv([])

    result = fetch_issue_data(db_path, path)

    assert result.empty
    assert list(result.columns) == EXPECTED_COLUMNS


def test_matches_original_sqlite_query(tmp_path):
    """Same input, old SQLite query vs new function: rows must be identical."""
    rows = [
        _issue("res-live-1", "invalid-date", field="start-date"),
        _issue("res-live-1", "invalid-date", field="start-date"),
        _issue("res-live-1", "missing-value", field=""),
        _issue("res-live-1", "patch", field="name"),
        _issue("res-live-2", "invalid-date", field="start-date", dataset="tree"),
        _issue(
            "res-live-2",
            "invalid-date",
            field="start-date",
            dataset="tree-preservation-zone",
        ),
        _issue("res-ended", "invalid-date", field="start-date"),
        _issue("res-not-in-collection", "invalid-date", field="start-date"),
        _issue("res-live-1", "not-in-specification", field="start-date"),
    ]
    db_path = _create_db(tmp_path / "digital-land.sqlite3", issue_rows=rows)
    csv_path = _write_issue_csv(tmp_path / "issues" / "issue.csv", rows)

    with closing(sqlite3.connect(db_path)) as conn:
        expected = pd.read_sql_query(ORIGINAL_SQL, conn)
    result = fetch_issue_data(db_path, csv_path)

    # date is compared in test_date_is_todays_utc_date; drop it here so the
    # test can't fail if the two calls straddle midnight
    pd.testing.assert_frame_equal(
        _sorted(result.drop(columns="date")),
        _sorted(expected.drop(columns="date")),
        check_dtype=False,
    )
