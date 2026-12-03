#!/usr/bin/env python3
import csv
import json
import time
import requests
from pathlib import Path
from datetime import datetime, timezone
from pipeline import normalize

ROOT = Path(__file__).resolve().parent

QUERIES = [
    ("English", 'page.title:"investment platform"'),
    ("English", 'page.title:"crypto investment"'),
    ("English", 'page.title:"high yield investment"'),
    ("English", 'page.title:"USDT mining"'),
    ("Arabic", 'page.title:"منصة استثمار"'),
    ("Arabic", 'page.title:"أرباح يومية"'),
    ("Russian", 'page.title:"инвестиционная платформа"'),
    ("Russian", 'page.title:"ежедневный доход"'),
    ("Chinese", 'page.title:"投资平台"'),
    ("Chinese", 'page.title:"每日收益"')
]

known = {
    normalize(x)[0]
    for x in (ROOT / "data/urls.txt").read_text().splitlines()
    if x.strip()
}

found = {}
errors = []

for language, query in QUERIES:
    try:
        r = requests.get(
            "https://urlscan.io/api/v1/search/",
            params={"q": query, "size": 20},
            timeout=30
        )

        if r.status_code == 429:
            print("Rate limit reached. Stopping.")
            break

        r.raise_for_status()

        for item in r.json().get("results", []):
            page = item.get("page", {})
            url = page.get("url", "")

            if not url.startswith(("https://", "http://")):
                continue

            host, _ = normalize(url)

            if host in known or host in found:
                continue

            found[host] = {
                "domain": host,
                "url": url,
                "query": query,
                "query_language": language,
                "search_engine": "urlscan.io",
                "search_title": page.get("title", ""),
                "discovered_utc": datetime.now(
                    timezone.utc
                ).isoformat(),
                "status": "UNVERIFIED_SEARCH_LEAD",
                "urlscan_report": item.get("result", "")
            }

        print(language, query, "| Total:", len(found))

    except Exception as e:
        errors.append({"query": query, "error": str(e)})
        print("Error:", e)

    time.sleep(3)

fields = [
    "domain", "url", "query", "query_language",
    "search_engine", "search_title", "discovered_utc",
    "status", "urlscan_report"
]

out = ROOT / "output"
out.mkdir(exist_ok=True)

with (out / "urlscan_leads.csv").open(
    "w", encoding="utf-8-sig", newline=""
) as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(found.values())

(out / "urlscan_errors.json").write_text(
    json.dumps(errors, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

print(f"\nFound {len(found)} unique new candidates.")
print("Saved output/urlscan_leads.csv")
