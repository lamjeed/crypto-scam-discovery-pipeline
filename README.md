# Crypto investment research pipeline — both jobs

**Plain English:** A pipeline is a repeatable sequence: find websites → read public content → detect language → flag claims → save evidence → export a table. It does not determine whether a website is fraudulent.

## Start here (Ubuntu / WSL)

```bash
unzip crypto_research_complete.zip
cd crypto_research_complete
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run_all.py
```

**What it does:** (1) attempts to retrieve all 22 known sites; (2) searches Bing RSS for additional Arabic/Russian/Chinese/English leads; (3) scans newly discovered sites; (4) exports CSV and HTML reports under `output/`. Discovery can fail if Bing blocks or changes its RSS endpoint; failures are logged, not concealed. To try another public provider, run `python run_all.py --engine duckduckgo`. It does not bypass CAPTCHAs, log in, submit forms, connect wallets, or download applications.

**Important output files:** `output/original22_results.csv`, `output/original22_report.html`, `output/discovered_leads.csv`, `output/new_leads_results.csv`, `output/combined_results.csv`. The last two only appear when discovery succeeds. `output/discovery_errors.json` records search failures. Snapshots are under `snapshots/`. `source_type` and `fetch_status` distinguish live fetches from inaccessible pages.

**Try it without internet:** `python run_all.py --offline-demo` uses only the five saved user-provided page samples; the other 17 remain unassessed. This is a demonstration, not a completed crawl.

**Limitations:** Search results are unverified leads, not validated advertising campaigns or scam reports. A search result's language is the language of the *query*, not a verified website language. The website analyzer reads public HTTP HTML; JavaScript-heavy sites may need manual browser inspection. Risk scores are heuristic screening priorities; independently validate quotes and claims. Never report or seek takedown solely on this output. Follow website terms and limit request volume.

**Research-ready description:** “I built a Python pipeline that attempts to scan 22 seed domains, discover additional leads through multilingual search queries, extract language and risk-indicator evidence from publicly accessible pages, and export auditable CSV reports. Unavailable sites and unverified search results are labeled separately.”

## Capstone Team - Quick Start

### Installation

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

### Prepare input files

    mkdir -p data output snapshots
    touch data/urls.txt

Add authorized research website URLs to data/urls.txt,
one URL per line.

### Run website analysis

    python3 pipeline.py

### Discover additional candidates

    python3 discover_urlscan.py

### Run the combined pipeline

    python3 run_all.py --skip-discovery

### Current Features

- Multilingual crypto scam discovery
- Automated red-flag detection
- Risk scoring and prioritization
- Search provenance tracking
- URLscan integration
- CSV report generation
- Takedown status tracking

### Current Limitations

- Search candidates require manual verification.
- Risk scores do not establish fraud.
- URLscan API restrictions may affect discovery.
- Full end-to-end integration testing is pending.
- Original research datasets are excluded from this repository.
- Use an isolated environment when investigating suspicious websites.

