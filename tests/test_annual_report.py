# SPDX-FileCopyrightText: 2026 Kartoza <info@kartoza.com>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for annual report generation and the report archive."""

import pytest
from pypdf import PdfReader, PdfWriter

from scripts.generate_annual_report import generate_annual_report
from scripts.generate_reports_index import find_reports, render


def test_annual_report_combines_months_in_order(tmp_path):
    """Each month is included in order with a bookmark."""
    for month in (1, 2):
        writer = PdfWriter()
        writer.add_blank_page(width=month * 100, height=100)
        writer.write(tmp_path / f"qgis-news-2024-{month:02d}.pdf")
        writer.close()

    output = tmp_path / "qgis-news-2024.pdf"
    generate_annual_report(2024, 2, tmp_path, output)

    reader = PdfReader(output)
    assert [page.mediabox.width for page in reader.pages] == [100, 200]
    assert [entry.title for entry in reader.outline] == ["January 2024", "February 2024"]
    assert reader.metadata.title == "QGIS News Year in Review 2024"


def test_annual_report_rejects_missing_months(tmp_path):
    """Do not publish an incomplete report silently."""
    output = tmp_path / "qgis-news-2024.pdf"
    with pytest.raises(FileNotFoundError, match="qgis-news-2024-02.pdf"):
        generate_annual_report(2024, 2, tmp_path, output)
    assert not output.exists()


def test_archive_includes_annual_and_monthly_reports(tmp_path):
    """Annual reports appear alongside monthly reports, newest year first."""
    for name in ("qgis-news-2024.pdf", "qgis-news-2024-12.pdf", "qgis-news-2024-13.pdf"):
        (tmp_path / name).touch()
    reports = find_reports(tmp_path)
    assert [report.path.name for report in reports] == [
        "qgis-news-2024-12.pdf",
        "qgis-news-2024.pdf",
    ]
    page = render(reports)
    assert reports[1].title == "Year in Review 2024"
    assert "Year in Review" in page
    assert "(qgis-news-2024.pdf)" in page
    assert "(qgis-news-2024-12.pdf)" in page
