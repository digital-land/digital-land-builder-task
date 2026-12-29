import csv
import importlib.util
from pathlib import Path

from click.testing import CliRunner

# concat-issues.py is hyphenated so it cannot be imported normally
MODULE_PATH = Path(__file__).parents[2] / "src" / "concat-issues.py"

FIELDS = [
    "field",
    "issue-type",
    "value",
    "line-number",
    "entry-number",
    "entity",
    "dataset",
    "message",
]


def _load():
    spec = importlib.util.spec_from_file_location("concat_issues", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_issue_csv(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerow(
            {
                "field": "geometry",
                "issue-type": "OSGB",
                "value": "",
                "line-number": 1,
                "entry-number": 1,
                "entity": 1,
                "dataset": "x",
                "message": "",
            }
        )


def _run(tmp_path, dataset_config):
    """Run concat-issues over title-boundary and conservation-area issues.

    Returns the set of pipelines written to issue.csv.
    """
    module = _load()
    input_dir = tmp_path / "issue"
    resource = "a" * 8
    _write_issue_csv(input_dir / "title-boundary" / f"{resource}.csv")
    _write_issue_csv(input_dir / "conservation-area" / f"{resource}.csv")

    out = tmp_path / "issues"
    result = CliRunner().invoke(
        module.process_issues,
        [
            "--issues-dir",
            str(out),
            "--input-dir",
            str(input_dir),
            "--dataset-config",
            str(dataset_config),
        ],
    )
    assert result.exit_code == 0, result.output

    rows = list(csv.DictReader(open(out / "issue.csv")))
    return {row["pipeline"] for row in rows}


def _write_config(path, text):
    path.write_text(text)
    return path


def test_excluded_dataset_issues_are_not_written(tmp_path):
    config = _write_config(
        tmp_path / "dataset-config.csv",
        "dataset,environment,issue-log\n"
        "title-boundary,production,false\n"
        "conservation-area,production,\n",
    )
    assert _run(tmp_path, config) == {"conservation-area"}


def test_blank_issue_log_includes_issues(tmp_path):
    config = _write_config(
        tmp_path / "dataset-config.csv",
        "dataset,environment,issue-log\n"
        "title-boundary,production,\n"
        "conservation-area,production,\n",
    )
    assert _run(tmp_path, config) == {"title-boundary", "conservation-area"}


def test_falls_back_to_old_list_without_issue_log_column(tmp_path):
    config = _write_config(
        tmp_path / "dataset-config.csv",
        "dataset,environment\n"
        "title-boundary,production\n"
        "conservation-area,production\n",
    )
    assert _run(tmp_path, config) == {"conservation-area"}


def test_falls_back_to_old_list_without_config_file(tmp_path):
    assert _run(tmp_path, tmp_path / "missing.csv") == {"conservation-area"}
