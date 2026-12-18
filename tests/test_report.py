# SPDX-FileCopyrightText: 2026 Kartoza <info@kartoza.com>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for report and show notes generation."""

import json
from datetime import date

import pytest

from qgis_news_gatherer.collectors.base import CollectorResult, NewsItem
from qgis_news_gatherer.config import ReportConfig
from qgis_news_gatherer.report import ShowNotesGenerator


async def test_pdf_and_json_use_same_collection(tmp_path, monkeypatch):
    """The structured archive contains the same collection used for the PDF."""
    from qgis_news_gatherer import cli

    class Collector:
        def __init__(self, config, console):
            pass

        async def safe_collect(self, force=False):
            assert not force
            return CollectorResult("releases", "Releases", [NewsItem(title="Release")])

        async def close(self):
            pass

    monkeypatch.setattr(cli, "COLLECTORS", {"releases": Collector})
    monkeypatch.setattr(
        ShowNotesGenerator,
        "generate_pdf",
        lambda self, path: path.write_text(self.results[0].items[0].title),
    )
    pdf, data = tmp_path / "report.pdf", tmp_path / "report.json"
    await cli.run_collection(ReportConfig(date(2024, 1, 1)), pdf, "pdf", False, False, False, data)
    assert pdf.read_text() == json.loads(data.read_text())["sections"][0]["items"][0]["title"]


class TestShowNotesGenerator:
    """Tests for ShowNotesGenerator class."""

    def test_add_result(self) -> None:
        """Test adding results to the report."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        result = CollectorResult(
            section_name="test",
            section_title="Test Section",
            items=[NewsItem(title="Item 1")],
        )
        report.add_result(result)
        assert len(report.results) == 1

    def test_format_timestamp_minutes(self) -> None:
        """Test timestamp formatting for minutes."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        assert report._format_timestamp(0) == "0:00"
        assert report._format_timestamp(65) == "1:05"
        assert report._format_timestamp(600) == "10:00"

    def test_format_timestamp_hours(self) -> None:
        """Test timestamp formatting for hours."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        assert report._format_timestamp(3600) == "1:00:00"
        assert report._format_timestamp(3665) == "1:01:05"
        assert report._format_timestamp(7200) == "2:00:00"

    def test_calculate_chapters(self) -> None:
        """Test chapter calculation."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="releases",
                section_title="Releases",
                items=[NewsItem(title="v1.0")],
            )
        )
        chapters = report._calculate_chapters()

        assert chapters == [
            {"title": "Releases", "item_count": 1, "seconds": 30, "timestamp": "0:30"}
        ]

    def test_calculate_chapters_includes_sections(self) -> None:
        """Test that chapters include sections with content."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="releases",
                section_title="Releases",
                items=[NewsItem(title="v1.0")],
            )
        )
        report.add_result(
            CollectorResult(
                section_name="empty",
                section_title="Empty Section",
                items=[],
            )
        )

        chapters = report._calculate_chapters()
        chapter_titles = [ch["title"] for ch in chapters]

        assert "Releases" in chapter_titles
        assert "Empty Section" not in chapter_titles

    def test_collect_all_links(self) -> None:
        """Test link collection and deduplication."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="test",
                section_title="Test",
                items=[
                    NewsItem(title="Item 1", url="https://example.com/1"),
                    NewsItem(title="Item 2", url="https://example.com/2"),
                    NewsItem(title="Item 3", url="https://example.com/1"),  # Duplicate
                ],
            )
        )

        links = report._collect_all_links()
        assert len(links) == 2  # Deduped

    def test_generate_youtube_description(self) -> None:
        """Test YouTube description generation."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="releases",
                section_title="Releases",
                items=[NewsItem(title="QGIS 3.40", url="https://qgis.org")],
            )
        )

        desc = report.generate_youtube_description()

        assert "March 2026" in desc
        assert "CHAPTERS" in desc
        assert "LINKS" in desc
        assert "qgis.org" in desc
        assert "Kartoza" in desc

    def test_generate_markdown_shownotes(self) -> None:
        """Test markdown show notes generation."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="releases",
                section_title="Releases",
                items=[
                    NewsItem(
                        title="QGIS 3.40",
                        url="https://qgis.org",
                        description="New release",
                        date=date(2026, 3, 15),
                    )
                ],
            )
        )

        md = report.generate_markdown_shownotes()

        assert "# QGIS Monthly News Show Notes - March 2026" in md
        assert "## Video Chapters" in md
        assert "## Releases" in md
        assert "### Talking Points" in md
        assert "QGIS 3.40" in md
        assert "YouTube Description" in md

    def test_generate_markdown_with_error(self) -> None:
        """Test markdown generation handles errors."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="test",
                section_title="Test Section",
                error="Something went wrong",
            )
        )

        md = report.generate_markdown_shownotes()
        assert "Error" in md
        assert "Something went wrong" in md

    def test_generate_markdown_footer(self) -> None:
        """Test markdown includes Kartoza footer."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        md = report.generate_markdown_shownotes()
        assert "Kartoza" in md
        assert "kartoza.com" in md

    def test_generate_json(self) -> None:
        """Test JSON report generation."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="test",
                section_title="Test Section",
                items=[NewsItem(title="Item 1", url="https://example.com")],
            )
        )

        json_str = report.generate_json()
        data = json.loads(json_str)

        assert data["target_month"] == "2026-03-01"
        assert "chapters" in data
        assert "sections" in data
        assert "all_links" in data
        assert "youtube_description" in data
        assert data["summary"]["total_items"] == 1

    def test_generate_html(self) -> None:
        """Test HTML generation."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="releases",
                section_title="Releases",
                items=[NewsItem(title="QGIS 3.40")],
            )
        )

        html = report.generate_html()

        assert "<!DOCTYPE html>" in html
        assert "QGIS Monthly News" in html
        assert "March 2026" in html
        assert "Releases" in html
        assert "QGIS 3.40" in html
        assert "Kartoza" in html
        assert "QGIS Year at a Glance" in html
        assert "TODAY ·" in html

    @pytest.mark.parametrize(
        ("item_count", "next_timestamp"), [(1, "1:15"), (4, "1:30"), (20, "3:00")]
    )
    def test_chapter_timing(self, item_count: int, next_timestamp: str) -> None:
        """Test section pacing and its minimum and maximum durations."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="releases",
                section_title="Releases",
                items=[NewsItem(title=f"Item {i}") for i in range(item_count)],
            )
        )
        report.add_result(
            CollectorResult(
                section_name="news",
                section_title="News",
                items=[NewsItem(title="News item")],
            )
        )
        assert report._calculate_chapters()[1]["timestamp"] == next_timestamp

    def test_chapters_exclude_errors(self) -> None:
        """Test failed sections do not create chapters."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="failed",
                section_title="Failed",
                items=[NewsItem(title="Item")],
                error="Failed",
            )
        )
        assert report._calculate_chapters() == []

    def test_chapters_sorted_by_timestamp(self) -> None:
        """Test that chapters are sorted by timestamp."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="releases",
                section_title="Releases",
                items=[NewsItem(title="v1.0")],
            )
        )
        report.add_result(
            CollectorResult(
                section_name="news",
                section_title="News",
                items=[NewsItem(title="News item")],
            )
        )

        chapters = report._calculate_chapters()

        assert [(ch["title"], ch["seconds"]) for ch in chapters] == [
            ("Releases", 30),
            ("News", 75),
        ]

    def test_summary_statistics(self) -> None:
        """Test summary statistics in markdown."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="success",
                section_title="Success",
                items=[NewsItem(title="Item 1"), NewsItem(title="Item 2")],
            )
        )
        report.add_result(
            CollectorResult(
                section_name="error",
                section_title="Error",
                error="Failed",
            )
        )

        md = report.generate_markdown_shownotes()

        assert "Total Items:** 2" in md
        assert "Sources:** 1/2" in md

    def test_json_summary_statistics(self) -> None:
        """Test JSON report summary statistics."""
        report = ShowNotesGenerator(date(2026, 3, 1))
        report.add_result(
            CollectorResult(
                section_name="success",
                section_title="Success",
                items=[NewsItem(title="Item 1"), NewsItem(title="Item 2")],
            )
        )
        report.add_result(
            CollectorResult(
                section_name="error",
                section_title="Error",
                error="Failed",
            )
        )

        json_str = report.generate_json()
        data = json.loads(json_str)

        assert data["summary"]["total_sections"] == 2
        assert data["summary"]["successful_sections"] == 1
        assert data["summary"]["total_items"] == 2


class TestBackwardsCompatibility:
    """Test backwards compatibility with old API."""

    def test_report_generator_alias(self) -> None:
        """Test that ReportGenerator alias works."""
        from qgis_news_gatherer.report import ReportGenerator

        report = ReportGenerator(date(2026, 3, 1))
        assert isinstance(report, ShowNotesGenerator)
