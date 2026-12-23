#!/usr/bin/env python3

import csv
import glob
import re
import os
import click

csv.field_size_limit(10 * 1024 * 1024)

DATASET_CONFIG_PATH = "config/pipeline/dataset-config.csv"

# Used until config's dataset-config.csv has an issue-log column.
# Otherwise title-boundary creates 54 Million OSGB issues slowing down the issues table
FALLBACK_EXCLUDED_DATASETS = {"title-boundary"}


def excluded_datasets(path=DATASET_CONFIG_PATH):
    """Datasets whose issues are left out of issue.csv: issue-log is "false" in config.

    A blank issue-log means the issues are included. Falls back to
    FALLBACK_EXCLUDED_DATASETS if the file or the issue-log column is missing.
    """
    try:
        with open(path, newline="") as f:
            reader = csv.DictReader(f)
            if "issue-log" not in (reader.fieldnames or []):
                return FALLBACK_EXCLUDED_DATASETS
            return {row["dataset"] for row in reader if row["issue-log"] == "false"}
    except FileNotFoundError:
        return FALLBACK_EXCLUDED_DATASETS


@click.command()
@click.option(
    "--issues-dir", default="issues/", help="Directory where issue.csv will be stored"
)
@click.option(
    "--input-dir", default="var/issue/", help="Directory containing issue CSV files"
)
@click.option(
    "--dataset-config",
    default=DATASET_CONFIG_PATH,
    help="config's pipeline/dataset-config.csv, giving each dataset's issue-log setting",
)
def process_issues(issues_dir, input_dir, dataset_config):
    """Processes issue CSV files and writes output."""
    excluded = excluded_datasets(dataset_config)

    fields = [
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
    os.makedirs(issues_dir, exist_ok=True)

    # Write to issue.csv
    with open(os.path.join(issues_dir, "issue.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()

        for path in glob.glob(f"{input_dir}/*/*.csv"):
            m = re.search(r"/([a-zA-Z0-9_-]+)/([a-f0-9]+).csv$", path)

            pipeline = m.group(1)
            resource = m.group(2)

            if pipeline in excluded:
                continue

            with open(path, newline="") as infile:
                for row in csv.DictReader(infile):
                    row["resource"] = resource
                    row["pipeline"] = pipeline
                    w.writerow(row)


if __name__ == "__main__":
    process_issues()
