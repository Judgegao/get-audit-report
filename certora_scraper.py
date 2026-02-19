import time
import logging
import os
import argparse
import json
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
import urllib.parse
import requests
from datetime import datetime
from download_pdfs import download_pdf

LOGS_DIR = "logs"
os.makedirs(LOGS_DIR, exist_ok=True)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(LOGS_DIR, "certora_scraper.log"), encoding='utf-8'),
        logging.StreamHandler(),
    ],
    force=True,
)
LOGGER = logging.getLogger(__name__)


def load_metadata(metadata_file):
    if os.path.exists(metadata_file):
        try:
            with open(metadata_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            LOGGER.warning(f"Failed to load metadata {metadata_file}: {e}")
    return {
        "reports": {},
        "last_update": None,
        "total_processed": 0,
    }


def save_metadata(metadata_file, metadata):
    try:
        metadata_parent = os.path.dirname(metadata_file)
        if metadata_parent:
            os.makedirs(metadata_parent, exist_ok=True)
        metadata["last_update"] = datetime.now().isoformat()
        metadata["total_processed"] = len(metadata.get("reports", {}))
        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
    except Exception as e:
        LOGGER.error(f"Failed to save metadata {metadata_file}: {e}")

def get_report_links(page):
    """
    Fetches the main reports page and extracts links to individual audit reports.
    """
    base_url = "https://www.certora.com/reports"
    LOGGER.info(f"Navigating to {base_url}")
    try:
        page.goto(base_url, wait_until='networkidle', timeout=60000)
        page.wait_for_selector('a[href^="/reports/"]', timeout=30000)
        content = page.content()
        soup = BeautifulSoup(content, 'html.parser')
        
        report_links = set()
        for a_tag in soup.find_all('a', href=lambda href: href and href.startswith('/reports/')):
            full_url = urllib.parse.urljoin(base_url, a_tag['href'])
            if full_url != base_url:
                report_links.add(full_url)
        
        LOGGER.info(f"Found {len(report_links)} unique report links.")
        return list(report_links)
    except Exception as e:
        LOGGER.error(f"Error fetching the main reports page: {e}")
        page.screenshot(path='debug_page.png')
        LOGGER.info("Saved a screenshot of the page to debug_page.png")
        return []

def get_pdf_link(page, report_url):
    """
    Visits an individual report page and extracts the PDF link.
    """
    LOGGER.info(f"Visiting report page: {report_url}")
    try:
        page.goto(report_url, wait_until='networkidle', timeout=60000)
        content = page.content()
        soup = BeautifulSoup(content, 'html.parser')
        
        # Strategy 1: Find link by CDN hostname in href
        pdf_link_tag = soup.find('a', href=lambda href: href and 'certora.cdn.prismic.io' in href)
        if pdf_link_tag and pdf_link_tag.has_attr('href'):
            pdf_url = pdf_link_tag['href']
            LOGGER.info(f"Found PDF link by CDN: {pdf_url}")
            return pdf_url

        # Strategy 2: Find link by text content, but more flexibly
        for text_to_find in ["View Verification Report", "View Audit Report"]:
            link_tag = soup.find(lambda tag: tag.name == 'a' and text_to_find in tag.get_text())
            if link_tag and link_tag.has_attr('href'):
                pdf_url = link_tag['href']
                LOGGER.info(f"Found PDF link by text '{text_to_find}': {pdf_url}")
                return pdf_url

        LOGGER.warning(f"Could not find PDF link on {report_url}")
        return None
    except Exception as e:
        LOGGER.error(f"Error processing page {report_url}: {e}")
        return None

def main():
    """
    Main function to orchestrate the scraping process.
    """
    parser = argparse.ArgumentParser(description="Scrape Certora report links and download PDFs immediately.")
    parser.add_argument("--download-dir", default="certora-report", help="Directory to save downloaded PDFs")
    parser.add_argument("--links-file", default="certora-report/certora_pdf_links.txt", help="File to save found PDF URLs")
    parser.add_argument("--metadata-file", default="metadata/certora_metadata.json", help="Metadata file for deduplication")
    parser.add_argument("--limit", type=int, default=0, help="Process only first N report pages (0 means all)")
    parser.add_argument("--headed", action="store_true", help="Run browser with UI (default is headless)")
    args = parser.parse_args()

    output_dir = args.download_dir
    os.makedirs(output_dir, exist_ok=True)
    metadata = load_metadata(args.metadata_file)

    pdf_links = []
    seen_pdf_links = set()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.headed)
        context = browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36')
        page = context.new_page()

        report_urls = get_report_links(page)

        if not report_urls:
            LOGGER.error("No report URLs found. Exiting.")
            browser.close()
            return

        if args.limit and args.limit > 0:
            report_urls = report_urls[:args.limit]
            LOGGER.info(f"Limiting run to first {len(report_urls)} report pages.")

        new_urls = [url for url in report_urls if url not in metadata.get("reports", {})]
        LOGGER.info(f"Found {len(report_urls)} report URLs, {len(new_urls)} unprocessed.")
        if not new_urls:
            LOGGER.info("No new report URLs to process.")
            browser.close()
            return

        with requests.Session() as session:
            total = len(new_urls)
            for idx, url in enumerate(new_urls, start=1):
                pdf_url = get_pdf_link(page, url)
                if not pdf_url:
                    time.sleep(1)
                    continue

                if pdf_url in seen_pdf_links:
                    LOGGER.info(f"Duplicate PDF URL found, skipping duplicate download: {pdf_url}")
                    time.sleep(1)
                    continue

                seen_pdf_links.add(pdf_url)
                pdf_links.append(pdf_url)
                try:
                    saved_path = download_pdf(pdf_url, output_dir, session=session, index=idx, total=total)
                    if saved_path:
                        metadata["reports"][url] = {
                            "report_url": url,
                            "pdf_url": pdf_url,
                            "saved_path": saved_path,
                            "processed_at": datetime.now().isoformat(),
                        }
                        save_metadata(args.metadata_file, metadata)
                except Exception as e:
                    LOGGER.error(f"Failed to download while scraping {pdf_url}: {e}")

                time.sleep(1)

        browser.close()

    if pdf_links:
        LOGGER.info(f"Found a total of {len(pdf_links)} PDF links.")
        output_path = args.links_file
        output_parent = os.path.dirname(output_path)
        if output_parent:
            os.makedirs(output_parent, exist_ok=True)
        with open(output_path, 'w') as f:
            for link in pdf_links:
                f.write(f"{link}\n")
        LOGGER.info(f"Successfully saved PDF links to {output_path}")
    else:
        LOGGER.warning("No PDF links were found across all reports.")

if __name__ == "__main__":
    main() 
