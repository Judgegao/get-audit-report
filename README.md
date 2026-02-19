# Audit Report Scrapers

Chinese version: [README_ZH.md](README_ZH.md)

## 1. Features

This repository contains three scrapers for audit/security report sources:

- `code4rena_scraper.py`
  - Discovers report URLs from multiple strategies.
  - Extracts report content and saves Markdown files.
  - Supports deduplication/resume via `code4rena_metadata.json`.
  - Writes logs to `logs/code4rena_scraper.log`.

- `openzeppelin_scraper.py`
  - Scrapes OpenZeppelin Research pages tagged as security audits.
  - Converts article content to Markdown in `openzepplin-report/`.
  - Supports deduplication/resume via `openzeppelin_metadata.json`.
  - Writes logs to `logs/openzeppelin_scraper.log`.

- `certora_scraper.py`
  - Crawls Certora report pages and finds PDF links.
  - Downloads PDFs into `certora-report/`.
  - Supports deduplication/resume via `certora_metadata.json`.
  - Writes logs to `logs/certora_scraper.log`.

## 2. Installation

### Requirements

- Python 3.10+ (recommended)
- pip

### Install dependencies

```bash
pip install -r requirements.txt
```

### Install Playwright browser (required for Certora scraper)

```bash
python -m playwright install chromium
```

## 3. Usage

### Code4rena (Markdown)

```bash
python code4rena_scraper.py
```

Outputs:
- `code4rena-report/` Markdown reports
- `code4rena_metadata.json` deduplication metadata
- `logs/code4rena_scraper.log` runtime log

### OpenZeppelin (Markdown)

```bash
python openzeppelin_scraper.py
```

Outputs:
- `openzepplin-report/` Markdown reports
- `openzeppelin_metadata.json` deduplication metadata
- `logs/openzeppelin_scraper.log` runtime log

### Certora (PDF)

```bash
python certora_scraper.py
```

Common options:
- `--download-dir` default: `certora-report`
- `--links-file` default: `certora-report/certora_pdf_links.txt`
- `--metadata-file` default: `certora_metadata.json`
- `--limit` default: `0` (all)
- `--headed` run browser in headed mode

Outputs:
- `certora-report/` downloaded PDFs
- `certora-report/certora_pdf_links.txt` discovered PDF links
- `certora_metadata.json` deduplication metadata
- `logs/certora_scraper.log` runtime log
