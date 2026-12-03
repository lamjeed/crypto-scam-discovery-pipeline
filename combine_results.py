import csv
from pathlib import Path
from pipeline import normalize

ROOT = Path(__file__).resolve().parent
out = ROOT / "output"

with (out / "research_summary.csv").open(
    encoding="utf-8-sig"
) as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)

known = {
    normalize(r["Website URL"])[0]
    for r in rows
}

source = out / "urlscan_leads.csv"

if source.exists():
    with source.open(encoding="utf-8-sig") as f:
        for lead in csv.DictReader(f):
            host = normalize(lead["url"])[0]

            if host in known:
                continue

            known.add(host)

            rows.append({
                "Website URL": lead["url"],
                "Search Engine": lead["search_engine"],
                "Search Term": lead["query"],
                "Discovery Method": "Automated search",
                "Language": "Unverified",
                "Red Flags": "Pending analysis",
                "Risk Score": "",
                "Priority": "UNASSESSED",
                "Needs Investigation": "YES",
                "Fetch Status": "Not analyzed",
                "URLscan Report": lead["urlscan_report"],
                "Similar Websites": "",
                "Takedown Status": "Not submitted",
                "Notes": "Unverified candidate; query language: "
                         + lead["query_language"]
            })

with (out / "final_research.csv").open(
    "w", encoding="utf-8-sig", newline=""
) as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()

    for row in rows:
        writer.writerow({
            k: "'" + v if isinstance(v, str)
            and v.lstrip().startswith(("=", "+", "-", "@"))
            else v
            for k, v in row.items()
        })

print(f"SUCCESS: {len(rows)} website records combined.")
