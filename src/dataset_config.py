import csv
import logging
import sqlite3

DATASET_CONFIG_PATH = "config/pipeline/dataset-config.csv"
TABLE = "dataset_config"


def load_dataset_config(db_path, csv_path=DATASET_CONFIG_PATH):
    """Load config's pipeline/dataset-config.csv into the dataset_config table.

    Loaded outside SqlitePackage because environment is deliberately not part
    of the specification (specification PR #234), so there is no schema for it.
    All CSV columns are copied; hyphens become underscores, as SqlitePackage does.
    """
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        rows = [[row.get(field) or "" for field in fields] for row in reader]

    columns = [field.replace("-", "_") for field in fields]
    column_sql = ", ".join(f'"{c}" TEXT' for c in columns)
    placeholders = ", ".join("?" for _ in columns)

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(f'DROP TABLE IF EXISTS "{TABLE}"')
        conn.execute(f'CREATE TABLE "{TABLE}" ({column_sql})')
        conn.executemany(f'INSERT INTO "{TABLE}" VALUES ({placeholders})', rows)
        conn.execute(f'CREATE INDEX "{TABLE}_dataset_index" ON "{TABLE}" ("dataset")')
        conn.commit()
    finally:
        conn.close()

    logging.info(f"loaded {len(rows)} rows into {TABLE}")
