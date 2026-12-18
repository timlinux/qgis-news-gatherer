# SPDX-FileCopyrightText: 2026 Kartoza <info@kartoza.com>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Generate a year-to-date summary from structured monthly reports."""

import argparse
import calendar
import json
import re
from collections import OrderedDict
from datetime import date
from pathlib import Path

from jinja2 import Environment, select_autoescape
from weasyprint import HTML

from qgis_news_gatherer.charts import time_series_chart
from qgis_news_gatherer.report import PDF_HTML_TEMPLATE, ShowNotesGenerator

SNAPSHOT_SECTIONS = {
    "analytics",
    "plugin_stats",
    "translations",
    "user_groups",
    "sustaining_members",
}
VIDEO_SECTIONS = {"youtube", "youtube_shorts"}

TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>QGIS News Annual Summary {{ year }}</title>
<style>""" + PDF_HTML_TEMPLATE.split("<style>", 1)[1].split("</style>", 1)[0] + """
.annual-timeline { display: flex; flex-wrap: wrap; gap: 8px; }
.annual-month { background: #f4f7f9; border-top: 4px solid #589632; padding: 8px;
                width: 23%; font-size: 9pt; }
.annual-item { break-inside: avoid; margin: 8px 0; padding: 8px;
               border-left: 3px solid #589632; background: #f4f7f9; }
.annual-item img { max-width: 180px; max-height: 100px; }
.annual-note { color: #555; font-size: 9pt; }
</style></head><body>
<div class="slide slide-title">
    <div class="header-badge">Free and Open Source GIS</div>
    <div class="header-content">
        {% if logo_data %}<img class="header-logo" src="data:image/png;base64,{{ logo_data }}" alt="QGIS Logo">{% endif %}
        <div><h1>Spatial without Compromise</h1>
        <div class="subtitle">QGIS News Annual Summary {{ year }}</div>
        <div class="tagline">January–{{ last_month_name }} {{ year }}</div></div>
    </div>
</div>
<div class="slide slide-content">
<h2>{{ year }} in Review</h2>
<p>January–{{ last_month_name }} {{ year }} (the final month may be partial).</p>
<p class="annual-note">Based on monthly collected reports. Historical backfills and source limits may
leave gaps; rankings are among collected items, not all published content.</p>
<h3>Year at a glance: collected activity</h3>
<div class="annual-timeline">
{% for month in timeline %}
<div class="annual-month"><strong>{{ month.name }}</strong><br>
{{ month.releases }} releases · {{ month.qeps }} QEP updates<br>{{ month.news }} feed items</div>
{% endfor %}
</div></div>
{% for section in sections %}
<div class="slide slide-content">
<h2>{{ section.title }}</h2>
{% if section.snapshot %}<p class="annual-note">Latest available snapshot ({{ section.snapshot }});
rolling and all-time figures are not annual totals.</p>{% endif %}
{% if section.video %}<p class="annual-note">Top 10 collected items by reported views across the period.
Views were recorded at different times.</p>{% endif %}
{% if section.errors %}<p class="annual-note">Incomplete data: {{ section.errors | join('; ') }}</p>{% endif %}
{% if section.name == 'analytics' %}
<h3>Monthly QGIS opens</h3>
{% if opens %}
{% if opens_chart %}<div class="chart-wrapper">{{ opens_chart | safe }}</div>{% endif %}
<p>{% for month, value in opens %}{{ month }}: {{ "{:,}".format(value) }}{% if not loop.last %} · {% endif %}{% endfor %}</p>
{% if opens_complete %}<p>Year-to-date total: {{ "{:,}".format(opens_total) }} opens.</p>
{% else %}<p class="annual-note">Year-to-date total unavailable: one or more months are missing.</p>{% endif %}
{% else %}<p class="annual-note">Monthly opens are unavailable for this period.</p>{% endif %}
<p class="annual-note">Monthly downloads by platform and a yearly download total are not available
from the current sources. Opens measure application starts, not downloads.</p>
{% endif %}
{% if section.name == 'plugin_stats' %}<p class="annual-note">Monthly downloads by plugin are not
available from the current sources; rolling 30-day rankings are not calendar-month totals.</p>{% endif %}
{% if section.name == 'releases' %}<p class="annual-note">Splash screens and changelog links are
shown for recognised QGIS release tags.</p>{% endif %}
{% if section['items'] %}
{% for item in section['items'] %}<div class="annual-item">
{% if item.url %}<a href="{{ item.url }}"><strong>{{ item.title }}</strong></a>{% else %}<strong>{{ item.title }}</strong>{% endif %}
{% if item.date %} ({{ item.date }}){% endif %}
{% if section.video %} — {{ "{:,}".format(item.metadata.get('views', 0) or 0) }} views{% endif %}
{% if item.splash_url %}<br><img src="{{ item.splash_url }}" alt="Release splash screen">{% endif %}
{% if item.changelog_url %}<br><a href="{{ item.changelog_url }}">Changelog</a>{% endif %}
{% if item.description %}<br>{{ item.description | striptags | truncate(300) }}{% endif %}</div>{% endfor %}
{% elif section.name == 'analytics' and opens %}
<p class="annual-note">No additional snapshot data available.</p>
{% else %}<p class="annual-note">No data available for this period.</p>{% endif %}
</div>
{% endfor %}
</body></html>"""


def build_summary(year: int, last_month: int, reports_dir: Path) -> dict:
    """Aggregate available monthly items without adding rolling snapshot metrics."""
    if not 1 <= year <= 9999 or not 1 <= last_month <= 12:
        raise ValueError("Invalid year or last month")

    sections: dict[str, dict] = OrderedDict()
    opens: dict[str, int] = {}
    end = date(year, last_month, calendar.monthrange(year, last_month)[1])
    for month in range(1, last_month + 1):
        path = reports_dir / f"qgis-news-{year:04d}-{month:02d}.json"
        data = json.loads(path.read_text())
        if data.get("target_month", "")[:7] != f"{year:04d}-{month:02d}":
            raise ValueError(f"Incorrect target month in {path}")
        for result in data["sections"]:
            name = result["section_name"]
            section = sections.setdefault(
                name,
                {
                    "name": name,
                    "title": result["section_title"],
                    "items": {},
                    "errors": [],
                    "snapshot": None,
                    "video": name in VIDEO_SECTIONS,
                },
            )
            if result.get("error"):
                section["errors"].append(f"{calendar.month_name[month]}: {result['error']}")
                continue
            section["errors"].extend(
                f"{calendar.month_name[month]}: {warning}" for warning in result.get("warnings", [])
            )
            if name in SNAPSHOT_SECTIONS:
                section["items"] = {}
                section["snapshot"] = f"{calendar.month_name[month]} {year}"
            for item in result.get("items", []):
                metadata = item.get("metadata") or {}
                item["metadata"] = metadata
                if name == "releases":
                    tag = metadata.get("tag_name", "")
                    match = re.fullmatch(r"final-(\d+)_(\d+)_(\d+)", tag)
                    if match:
                        item["splash_url"] = (
                            f"https://raw.githubusercontent.com/qgis/QGIS/{tag}"
                            "/images/splash/splash.png"
                        )
                        item["changelog_url"] = (
                            "https://changelog.qgis.org/en/qgis/version/"
                            f"{match.group(1)}.{match.group(2)}"
                        )
                if name == "analytics" and metadata.get("metric") == "monthly_history":
                    for key, value in metadata.get("data", {}).items():
                        if key in {f"{year:04d}-{m:02d}" for m in range(1, last_month + 1)}:
                            opens[key] = value
                    continue
                if metadata.get("metric") == "youtube_summary":
                    continue
                if name not in SNAPSHOT_SECTIONS and item.get("date"):
                    item_date = date.fromisoformat(item["date"])
                    if not date(year, 1, 1) <= item_date <= end:
                        continue
                key = (
                    (item.get("url"), item.get("title"))
                    if name in SNAPSHOT_SECTIONS
                    else item.get("url") or item.get("title", "")
                )
                section["items"][key] = item

    for section in sections.values():
        items = list(section["items"].values())
        if section["video"]:
            items.sort(key=lambda item: item.get("metadata", {}).get("views", 0) or 0, reverse=True)
        section["items"] = items[:10] if section["video"] else items
    timeline = []
    for month in range(1, last_month + 1):
        counts = {"releases": 0, "qeps": 0, "news": 0}
        for section in sections.values():
            key = section["name"]
            if key == "news_feed":
                key = "news"
            if key not in counts:
                continue
            counts[key] += sum(
                1
                for item in section["items"]
                if (item.get("date") or "").startswith(f"{year:04d}-{month:02d}-")
            )
        timeline.append({"name": calendar.month_name[month], **counts})
    opens_complete = len(opens) == last_month
    return {
        "year": year,
        "month_str": f"Year in Review {year}",
        "last_month_name": calendar.month_name[last_month],
        "sections": list(sections.values()),
        "timeline": timeline,
        "opens": sorted(opens.items()),
        "opens_complete": opens_complete,
        "opens_total": sum(opens.values()),
        "opens_chart": time_series_chart(sorted(opens.items()), "Monthly QGIS opens")
        if opens_complete
        else "",
        "logo_data": ShowNotesGenerator._load_logo(),
        "hero_bg_data": ShowNotesGenerator._load_hero_bg() or "",
    }


def generate_annual_summary(year: int, last_month: int, reports_dir: Path, output: Path) -> None:
    """Render a summary PDF, requiring an input report for every month."""
    summary = build_summary(year, last_month, reports_dir)
    template = Environment(autoescape=select_autoescape(default=True)).from_string(TEMPLATE)
    HTML(string=template.render(**summary)).write_pdf(output)


def main() -> None:
    """Generate an annual summary PDF."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int)
    parser.add_argument("--last-month", type=int, default=12)
    parser.add_argument("--reports-dir", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    generate_annual_summary(args.year, args.last_month, args.reports_dir, args.output)


if __name__ == "__main__":
    main()
