#!/usr/bin/env python3
"""Automated discovery, provenance tracking and analysis."""

import argparse
import subprocess
import sys
import csv
from pathlib import Path
from pipeline import normalize

ROOT = Path(__file__).resolve().parent

def run(*args):
    print("\n>>>", " ".join(map(str, args)), flush=True)
    subprocess.run(
        [sys.executable, *map(str, args)],
        cwd=ROOT,
        check=True
    )

def import_leads(filename="discovered_leads.csv"):
    source = ROOT / "output" / filename
    history = ROOT / "data/search_history.csv"
    seeds = ROOT / "data/urls.txt"

    fields = [
        "website_url", "search_engine", "search_term",
        "discovery_method", "urlscan_report",
        "similar_websites", "takedown_status", "notes"
    ]

    existing = []
    if history.exists():
        with history.open(encoding="utf-8-sig") as f:
            existing = list(csv.DictReader(f))

    urls = [
        x.strip() for x in seeds.read_text().splitlines()
        if x.strip()
    ]

    known = {normalize(x)[0] for x in urls}
    added = 0

    if not source.exists():
        return 0

    with source.open(encoding="utf-8-sig") as f:
        for lead in csv.DictReader(f):
            url = lead["url"]
            host = normalize(url)[0]

            if host in known:
                continue

            print("\nWebsite:", url)
            print("Title:", lead["search_title"])
            print("Engine:", lead["search_engine"])
            print("Search term:", lead["query"])

            answer = input(
                "Relevant research candidate? [y/N]: "
            ).strip().lower()

            if answer != "y":
                continue

            urls.append(url)
            known.add(host)

            existing.append({
                "website_url": url,
                "search_engine": lead["search_engine"],
                "search_term": lead["query"],
                "discovery_method": "automated_search",
                "urlscan_report": lead.get("urlscan_report", ""),
                "similar_websites": "",
                "takedown_status": "Not submitted",
                "notes": "Unverified search lead; relevance approved"
            })

            added += 1

    if added:
        with history.open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(existing)

        seeds.write_text(
            "\n".join(urls) + "\n",
            encoding="utf-8"
        )

    return added

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--engine", choices=[
        "bing", "duckduckgo"
    ], default="bing")
    p.add_argument("--max-new", type=int, default=20)
    p.add_argument("--timeout", type=int, default=12)
    p.add_argument("--urlscan", action="store_true")
    p.add_argument("--skip-discovery", action="store_true")
    p.add_argument("--offline-demo", action="store_true")
    args = p.parse_args()

    if args.offline_demo:
        run("pipeline.py", "--seeded-offline")
        print("OFFLINE DEMO ONLY")
        return

    if args.urlscan:
        added = import_leads("urlscan_leads.csv")
        print(f"Imported {added} URLscan candidates.")

    elif not args.skip_discovery:
        run(
            "discover.py",
            "--engine", args.engine,
            "--max-new", args.max_new,
            "--timeout", args.timeout
        )

        added = import_leads()
        print(f"\nImported {added} relevant candidates.")

    run("pipeline.py", "--timeout", args.timeout)

    run("combine_results.py")
    print("\nDONE")
    print("Open output/research_summary.csv")

if __name__ == "__main__":
    main()
