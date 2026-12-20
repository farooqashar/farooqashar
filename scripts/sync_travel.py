#!/usr/bin/env python3
"""Pull travel stats from Notion and update data/travel.json and README.md.

Reads the visited-places databases under "Ashar Lists / Travel" in Notion,
writes the full lists to data/travel.json (for the portfolio, ashar-travel,
the MCP server, etc. to use later), and rewrites the travel line in README.md
between the TRAVEL:START / TRAVEL:END markers.

Needs one environment variable: NOTION_TOKEN (a read-only internal
integration that has been connected to the Travel page in Notion).
Uses only the Python standard library.
"""

import json
import os
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
NOTION_VERSION = "2022-06-28"

# Notion database IDs. "status": True means only rows with Status = "Done"
# count as visited (so planned entries like "Not started" are ignored).
DATABASES = {
    "countries": {"id": "011a5f9531224b9a87683cc7bd3e61e2", "status": True},
    "us_states": {"id": "648d9e7af5ec489fbf65e5ea7c93635e", "status": True},
    "cities":    {"id": "19c3e7a8915a471c993dc2f51378a9e0", "status": False},
    "airports":  {"id": "ad92b579ed684e2b9465c3d228413991", "status": True},
    "airlines":  {"id": "4e6f038738d947758a2b84943140c76e", "status": True},
}

README_LINE = (
    "🌍 **{countries}** countries · 🗽 **{us_states}** US states & territories · "
    "🏙️ **{cities}** cities · 🛬 **{airports}** airports · ✈️ **{airlines}** airlines"
)


def notion_query(database_id, token, only_done):
    """Return every row of a Notion database (handles pagination)."""
    url = f"https://api.notion.com/v1/databases/{database_id}/query"
    body = {"page_size": 100}
    if only_done:
        body["filter"] = {"property": "Status", "status": {"equals": "Done"}}
    rows = []
    while True:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": NOTION_VERSION,
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        rows.extend(data["results"])
        if not data.get("has_more"):
            return rows
        body["start_cursor"] = data["next_cursor"]


def title_of(page):
    """Get the text of a row's title column, whatever it is named."""
    for prop in page["properties"].values():
        if prop["type"] == "title":
            return "".join(t["plain_text"] for t in prop["title"]).strip()
    return ""


def build_travel(fetch):
    """fetch(database_id, only_done) -> list of Notion rows."""
    travel = {}
    for key, cfg in DATABASES.items():
        # Count rows, not unique names: two different places can share a name
        # (e.g. Cambridge, MA and Cambridge, UK).
        names = [name for name in (title_of(row) for row in fetch(cfg["id"], cfg["status"])) if name]
        travel[key] = {"count": len(names), "names": sorted(names)}
    return travel


def update_readme(readme_text, travel):
    counts = {key: value["count"] for key, value in travel.items()}
    block = f"<!-- TRAVEL:START -->\n{README_LINE.format(**counts)}\n<!-- TRAVEL:END -->"
    pattern = re.compile(r"<!-- TRAVEL:START -->.*?<!-- TRAVEL:END -->", re.S)
    if not pattern.search(readme_text):
        sys.exit("README.md is missing the <!-- TRAVEL:START --> / <!-- TRAVEL:END --> markers")
    return pattern.sub(block, readme_text)


def main():
    token = os.environ.get("NOTION_TOKEN")
    if not token:
        sys.exit("NOTION_TOKEN is not set (add it as a repository secret)")

    travel = build_travel(lambda db_id, only_done: notion_query(db_id, token, only_done))

    data_file = ROOT / "data" / "travel.json"
    data_file.parent.mkdir(exist_ok=True)
    data_file.write_text(json.dumps(travel, indent=2, ensure_ascii=False) + "\n")

    readme = ROOT / "README.md"
    readme.write_text(update_readme(readme.read_text(), travel))

    print({key: value["count"] for key, value in travel.items()})


if __name__ == "__main__":
    main()
