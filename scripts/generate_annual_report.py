# SPDX-FileCopyrightText: 2026 Kartoza <info@kartoza.com>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Combine monthly report PDFs into a year-to-date report."""

import argparse
from calendar import month_name
from pathlib import Path

from pypdf import PdfWriter


def generate_annual_report(year: int, last_month: int, reports_dir: Path, output: Path) -> None:
    """Combine January through last_month, failing if any report is missing."""
    if not 1 <= year <= 9999 or not 1 <= last_month <= 12:
        raise ValueError("Invalid year or last month")

    reports = [
        reports_dir / f"qgis-news-{year:04d}-{month:02d}.pdf" for month in range(1, last_month + 1)
    ]
    missing = [str(path) for path in reports if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing monthly reports: {', '.join(missing)}")

    writer = PdfWriter()
    try:
        for month, path in enumerate(reports, start=1):
            writer.append(str(path), outline_item=f"{month_name[month]} {year}")
        writer.add_metadata({"/Title": f"QGIS News Year in Review {year}"})
        with output.open("wb") as stream:
            writer.write(stream)
    finally:
        writer.close()


def main() -> None:
    """Generate an annual report from monthly PDFs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int)
    parser.add_argument("--last-month", type=int, default=12)
    parser.add_argument("--reports-dir", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    generate_annual_report(args.year, args.last_month, args.reports_dir, args.output)


if __name__ == "__main__":
    main()
