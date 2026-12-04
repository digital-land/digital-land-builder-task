import sqlite3

from dataset_config import load_dataset_config


def write_csv(path, text):
    path.write_text(text)
    return path


def test_loads_all_rows_and_columns(tmp_path):
    csv_path = write_csv(
        tmp_path / "dataset-config.csv",
        "dataset,environment\n"
        "ancient-woodland,production\n"
        "document-type,staging\n"
        "company,\n",
    )
    db = tmp_path / "test.sqlite3"

    load_dataset_config(str(db), str(csv_path))

    conn = sqlite3.connect(db)
    rows = conn.execute(
        "SELECT dataset, environment FROM dataset_config ORDER BY dataset"
    ).fetchall()
    conn.close()
    assert rows == [
        ("ancient-woodland", "production"),
        ("company", ""),
        ("document-type", "staging"),
    ]


def test_extra_columns_are_kept_with_underscores(tmp_path):
    csv_path = write_csv(
        tmp_path / "dataset-config.csv",
        "dataset,environment,some-setting\nancient-woodland,production,x\n",
    )
    db = tmp_path / "test.sqlite3"

    load_dataset_config(str(db), str(csv_path))

    conn = sqlite3.connect(db)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(dataset_config)")]
    conn.close()
    assert cols == ["dataset", "environment", "some_setting"]


def test_reload_replaces_table(tmp_path):
    csv_path = write_csv(
        tmp_path / "dataset-config.csv", "dataset,environment\na,production\n"
    )
    db = tmp_path / "test.sqlite3"

    load_dataset_config(str(db), str(csv_path))
    load_dataset_config(str(db), str(csv_path))

    conn = sqlite3.connect(db)
    (count,) = conn.execute("SELECT count(*) FROM dataset_config").fetchone()
    conn.close()
    assert count == 1
