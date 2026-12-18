# SPDX-FileCopyrightText: 2026 Kartoza <info@kartoza.com>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for annual report generation and the report archive."""

import json

import pytest
from pypdf import PdfReader, PdfWriter

from scripts.generate_annual_report import generate_annual_report
from scripts.generate_annual_summary import build_summary, generate_annual_summary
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
    for name in (
        "qgis-news-2024.pdf",
        "qgis-news-2024-summary.pdf",
        "qgis-news-2024-12.pdf",
        "qgis-news-2024-13.pdf",
    ):
        (tmp_path / name).touch()
    reports = find_reports(tmp_path)
    assert [report.path.name for report in reports] == [
        "qgis-news-2024-12.pdf",
        "qgis-news-2024.pdf",
        "qgis-news-2024-summary.pdf",
    ]
    page = render(reports)
    assert reports[1].title == "Year in Review — Detailed 2024"
    assert "Year in Review" in page
    assert "(qgis-news-2024.pdf)" in page
    assert "(qgis-news-2024-summary.pdf)" in page
    assert "(qgis-news-2024-12.pdf)" in page


def _write_month(tmp_path, month, sections):
    (tmp_path / f"qgis-news-2024-{month:02d}.json").write_text(
        json.dumps({"target_month": f"2024-{month:02d}-01", "sections": sections})
    )


def _section(name, items, **kwargs):
    return {"section_name": name, "section_title": name.title(), "items": items, **kwargs}


def test_summary_aggregates_rankings_and_monthly_opens(tmp_path):
    for month in (1, 2):
        videos = [
            {
                "title": f"Video {month}-{i}",
                "url": f"https://example.org/{month}-{i}",
                "date": f"2024-{month:02d}-01",
                "metadata": {"views": month * 100 + i},
            }
            for i in range(8)
        ]
        _write_month(
            tmp_path,
            month,
            [
                _section("youtube", videos),
                _section(
                    "analytics",
                    [
                        {
                            "title": "history",
                            "metadata": {
                                "metric": "monthly_history",
                                "data": {f"2024-{month:02d}": month * 100},
                            },
                        },
                        {
                            "title": f"Rolling snapshot {month}",
                            "url": "https://example.org/dashboard",
                        },
                    ],
                ),
                _section(
                    "releases",
                    [
                        {"title": "Release", "url": "https://example.org/release"},
                        {"title": "Out of period", "date": "2023-12-01"},
                    ],
                ),
            ],
        )
    summary = build_summary(2024, 2, tmp_path)
    sections = {section["name"]: section for section in summary["sections"]}
    assert len(sections["youtube"]["items"]) == 10
    assert sections["youtube"]["items"][0]["title"] == "Video 2-7"
    assert len(sections["releases"]["items"]) == 1
    assert sections["analytics"]["snapshot"] == "February 2024"
    assert sections["analytics"]["items"][0]["title"] == "Rolling snapshot 2"
    assert summary["opens"] == [("2024-01", 100), ("2024-02", 200)]
    assert summary["opens_complete"] and summary["opens_total"] == 300

    output = tmp_path / "summary.pdf"
    generate_annual_summary(2024, 2, tmp_path, output)
    text = " ".join(page.extract_text() for page in PdfReader(output).pages)
    assert "QGIS News Annual Summary 2024" in text
    assert "Year-to-date total: 300 opens" in text
    assert "Rolling snapshot 2" in text
    assert "Rolling snapshot 1" not in text


def test_summary_reports_missing_data_and_rejects_missing_months(tmp_path):
    _write_month(tmp_path, 1, [_section("analytics", [], error="Unavailable")])
    _write_month(
        tmp_path,
        2,
        [
            _section(
                "analytics",
                [
                    {
                        "title": "history",
                        "metadata": {"metric": "monthly_history", "data": {"2024-02": 200}},
                    }
                ],
            )
        ],
    )
    summary = build_summary(2024, 2, tmp_path)
    assert not summary["opens_complete"]
    assert summary["sections"][0]["errors"] == ["January: Unavailable"]
    output = tmp_path / "summary.pdf"
    generate_annual_summary(2024, 2, tmp_path, output)
    text = " ".join(page.extract_text() for page in PdfReader(output).pages)
    assert "total unavailable" in text
    assert "not available" in text
    with pytest.raises(FileNotFoundError):
        build_summary(2024, 3, tmp_path)


def test_summary_rejects_wrong_target_month(tmp_path):
    _write_month(tmp_path, 1, [])
    (tmp_path / "qgis-news-2024-02.json").write_text(
        json.dumps({"target_month": "2023-02-01", "sections": []})
    )
    with pytest.raises(ValueError, match="Incorrect target month"):
        build_summary(2024, 2, tmp_path)


def test_summary_retains_all_feed_items_and_latest_qep_status(tmp_path):
    feed = [
        {
            "title": f"Feed item {i:02d}",
            "url": f"https://example.org/feed/{i}",
            "date": "2024-01-15",
        }
        for i in range(35)
    ]
    qep = {
        "title": "[Open] Proposal",
        "url": "https://example.org/qep/1",
        "date": "2024-01-10",
        "metadata": {"state": "open", "merged": False},
    }
    _write_month(tmp_path, 1, [_section("news_feed", feed), _section("qeps", [qep])])
    qep = {**qep, "title": "[Merged] Proposal", "metadata": {"merged": True}}
    _write_month(tmp_path, 2, [_section("qeps", [qep])])

    summary = build_summary(2024, 2, tmp_path)
    sections = {section["name"]: section for section in summary["sections"]}
    assert len(sections["news_feed"]["items"]) == 35
    assert sections["qeps"]["items"][0]["title"] == "[Merged] Proposal"
    assert summary["timeline"][0]["news"] == 35

    output = tmp_path / "summary.pdf"
    generate_annual_summary(2024, 2, tmp_path, output)
    text = " ".join(page.extract_text() for page in PdfReader(output).pages)
    assert "Spatial without Compromise" in " ".join(text.split())
    assert "Feed item 00" in text and "Feed item 34" in text
    assert "[Merged] Proposal" in text


def test_summary_release_links_are_derived_from_valid_tags(tmp_path):
    _write_month(
        tmp_path,
        1,
        [
            _section(
                "releases",
                [
                    {"title": "4.4.0", "metadata": {"tag_name": "final-4_4_0"}},
                    {"title": "Other", "metadata": {"tag_name": "../../other"}},
                ],
            )
        ],
    )
    releases = build_summary(2024, 1, tmp_path)["sections"][0]["items"]
    assert releases[0]["splash_url"] == (
        "https://raw.githubusercontent.com/qgis/QGIS/final-4_4_0/images/splash/splash.png"
    )
    assert releases[0]["changelog_url"] == "https://changelog.qgis.org/en/qgis/version/4.4"
    assert "splash_url" not in releases[1]
