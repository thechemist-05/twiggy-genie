"""Seeding command: python -m app.ingest --data-dir ../data/raw --report-dir ../reports"""

import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine

from app.config import get_settings
from app.ingest.pipeline import import_dataset, load_dataset, render_markdown


def main() -> int:
    parser = argparse.ArgumentParser(description="Import the Twiggy dataset into PostgreSQL.")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    args = parser.parse_args()

    dataset = load_dataset(args.data_dir)
    engine = create_engine(get_settings().database_url)
    with engine.begin() as conn:
        report = import_dataset(conn, dataset)

    args.report_dir.mkdir(parents=True, exist_ok=True)
    (args.report_dir / "import_report.json").write_text(
        report.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    (args.report_dir / "IMPORT_REPORT.md").write_text(render_markdown(report), encoding="utf-8")
    print(
        f"Imported {report.accepted['restaurants']} restaurants and {report.accepted['dishes']} "
        f"dishes. Rejected {len(report.rejected)}, corrected {len(report.corrected)}, "
        f"warnings {len(report.warnings)}."
    )
    for issue in report.rejected:
        print(f"  rejected {issue.record}: {issue.reason}", file=sys.stderr)
    return 1 if report.rejected else 0  # valid rows are saved, but automation must notice


if __name__ == "__main__":
    raise SystemExit(main())
