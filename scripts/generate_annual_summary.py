# SPDX-FileCopyrightText: 2026 Kartoza <info@kartoza.com>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Generate a year-to-date summary from structured monthly reports."""

import argparse
import calendar
import json
from collections import OrderedDict
from datetime import date
from pathlib import Path

from jinja2 import Environment, select_autoescape
from weasyprint import HTML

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
<style>
body { font: 11pt sans-serif; color: #23313a; }
h1, h2 { color: #589632; } h2 { margin-top: 1.5em; }
li { margin-bottom: .5em; } .note { color: #555; }
table { border-collapse: collapse; } td, th { padding: .3em 1em; border: 1px solid #bbb; }
@page { margin: 18mm; }
</style></head><body>
<h1>QGIS News Annual Summary {{ year }}</h1>
<p>January–{{ last_month_name }} {{ year }} (year to date; the final month may be partial).</p>
<p class="note">Based on monthly collected reports. Historical backfills and source limits may
leave gaps; rankings are among collected items, not all published content.</p>
{% for section in sections %}
<h2>{{ section.title }}</h2>
{% if section.snapshot %}<p class="note">Latest available snapshot ({{ section.snapshot }});
rolling and all-time figures are not annual totals.</p>{% endif %}
{% if section.video %}<p class="note">Top 10 collected items by reported views across the period.
Views were recorded at different times.</p>{% endif %}
{% if section.errors %}<p class="note">Incomplete data: {{ section.errors | join('; ') }}</p>{% endif %}
{% if section.name == 'analytics' %}
<h3>Monthly QGIS opens</h3>
{% if opens %}
<table><tr><th>Month</th><th>Opens</th></tr>
{% for month, value in opens %}<tr><td>{{ month }}</td><td>{{ "{:,}".format(value) }}</td></tr>{% endfor %}
</table>
{% if opens_complete %}<p>Year-to-date total: {{ "{:,}".format(opens_total) }} opens.</p>
{% else %}<p class="note">Year-to-date total unavailable: one or more months are missing.</p>{% endif %}
{% else %}<p class="note">Monthly opens are unavailable for this period.</p>{% endif %}
<p class="note">Monthly downloads by platform and a yearly download total are not available
from the current sources. Opens measure application starts, not downloads.</p>
{% endif %}
{% if section['items'] %}<ul>
{% for item in section['items'] %}<li><strong>{{ item.title }}</strong>
{% if item.date %} ({{ item.date }}){% endif %}
{% if section.video %} — {{ "{:,}".format(item.metadata.get('views', 0) or 0) }} views{% endif %}
{% if item.description %}<br>{{ item.description | striptags | truncate(300) }}{% endif %}</li>{% endfor %}
</ul>{% elif section.name == 'analytics' and opens %}
<p class="note">No additional snapshot data available.</p>
{% else %}<p class="note">No data available for this period.</p>{% endif %}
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
        section["items"] = items[:10]
    return {
        "year": year,
        "last_month_name": calendar.month_name[last_month],
        "sections": list(sections.values()),
        "opens": sorted(opens.items()),
        "opens_complete": len(opens) == last_month,
        "opens_total": sum(opens.values()),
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
