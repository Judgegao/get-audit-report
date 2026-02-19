import time
import os
import logging
import re
import json
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
import html2text
from datetime import datetime

LOGS_DIR = "logs"
os.makedirs(LOGS_DIR, exist_ok=True)

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(LOGS_DIR, "openzeppelin_scraper.log"), encoding='utf-8'),
        logging.StreamHandler(),
    ],
    force=True,
)

# Base URL for the research page (dynamic site)
BASE_URL = "https://www.openzeppelin.com/research"
SECURITY_AUDITS_HASH = "#security-audits"
REPORTS_DIR = "openzepplin-report"
METADATA_FILE = "metadata/openzeppelin_metadata.json"
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

def load_metadata(metadata_file: str):
    if os.path.exists(metadata_file):
        try:
            with open(metadata_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logging.warning(f"Failed to load metadata {metadata_file}: {e}")
    return {
        "reports": {},
        "last_update": None,
        "total_processed": 0,
    }


def save_metadata(metadata_file: str, metadata: dict):
    try:
        metadata_parent = os.path.dirname(metadata_file)
        if metadata_parent:
            os.makedirs(metadata_parent, exist_ok=True)
        metadata["last_update"] = datetime.now().isoformat()
        metadata["total_processed"] = len(metadata.get("reports", {}))
        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logging.error(f"Failed to save metadata {metadata_file}: {e}")


def normalize_report_url(href: str) -> str | None:
    """
    Normalize report URL and keep only OpenZeppelin news detail pages.
    """
    if not href or href.startswith("#"):
        return None

    full_url = urljoin(BASE_URL, href).split("#")[0]
    parsed = urlparse(full_url)
    if "openzeppelin.com" not in parsed.netloc:
        return None
    if "/news/" not in parsed.path:
        return None
    return full_url

def get_report_urls():
    """
    从 research 主页面精确提取 `tag-security-audits` 的报告链接。
    """
    try:
        report_links = set()

        resp = requests.get(BASE_URL, headers=REQUEST_HEADERS, timeout=60)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # 仅匹配带 tag-security-audits 的卡片，避免把其它类别误算进来
        for article in soup.select("article.post.tag-security-audits"):
            link = article.select_one("a.main-link[href]")
            if not link:
                continue
            normalized = normalize_report_url(link.get("href", ""))
            if normalized:
                report_links.add(normalized)

        if not report_links:
            logging.warning(f"No report URLs found on {BASE_URL}{SECURITY_AUDITS_HASH}")

        logging.info(f"Scraped {len(report_links)} URLs from {BASE_URL}{SECURITY_AUDITS_HASH}")
        return sorted(report_links)

    except Exception as e:
        logging.error(f"Error fetching page {BASE_URL}{SECURITY_AUDITS_HASH}: {e}")
        return []


def is_security_audit_page(soup: BeautifulSoup) -> bool:
    """
    Double check article category is Security Audits.
    """
    category_candidates = []
    for selector in [
        'a[href*="security-audits"]',
        'a.category-link',
        '[data-testid*="category"]',
        '.breadcrumb a',
    ]:
        for node in soup.select(selector):
            text = node.get_text(" ", strip=True)
            if text:
                category_candidates.append(text)
            href = node.get("href", "")
            if "security-audits" in href:
                return True

    return any(re.search(r"security\s+audits", text, re.IGNORECASE) for text in category_candidates)

def scrape_and_convert_report(report_url):
    """
    Scrapes a single report page, converts its content to Markdown,
    and saves it to a file.
    """
    try:
        logging.info(f"Scraping report: {report_url}")
        resp = requests.get(report_url, headers=REQUEST_HEADERS, timeout=60)
        resp.raise_for_status()
        html = resp.text
        soup = BeautifulSoup(html, 'html.parser')

        if not is_security_audit_page(soup):
            logging.info(f"Skip non-security-audit page: {report_url}")
            return None

        content_selectors = [
            'article',
            'main',
            '[role="main"]',
            '.article-content',
            '.blog-post',
            '.content',
        ]

        article_content = None
        for selector in content_selectors:
            article_content = soup.select_one(selector)
            if article_content:
                break

        if not article_content:
            logging.warning(f"Could not find main content for {report_url}")
            return None

        for tag in article_content.find_all(['nav', 'header', 'footer', 'script', 'style']):
            tag.decompose()

        h = html2text.HTML2Text()
        h.ignore_links = False
        markdown_content = h.handle(str(article_content))

        title_tag = soup.find('h1') or soup.find('title')
        if title_tag:
            title = title_tag.text.strip()
        else:
            logging.warning(f"Could not find title for {report_url}, using URL slug.")
            title = report_url.rstrip('/').split('/')[-1]

        filename = "".join(c for c in title if c.isalnum() or c in (' ', '_', '-')).rstrip()
        if not filename:
            filename = report_url.rstrip('/').split('/')[-1]
        filepath = os.path.join(REPORTS_DIR, f"{filename}.md")

        header = f"# {title}\n\nSource: {report_url}\n\n"
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(header + markdown_content)
        logging.info(f"Successfully saved report to {filepath}")
        return {
            "url": report_url,
            "title": title,
            "file_path": filepath,
            "content_length": len(markdown_content),
            "processed_at": datetime.now().isoformat(),
        }

    except Exception as e:
        logging.error(f"An error occurred while processing {report_url}: {e}")
        return None

def main():
    """
    Main function to run the scraper.
    """
    if not os.path.exists(REPORTS_DIR):
        os.makedirs(REPORTS_DIR)
    metadata = load_metadata(METADATA_FILE)

    report_urls = get_report_urls()
    logging.info(f"Found a total of {len(report_urls)} report URLs.")
    new_urls = [url for url in report_urls if url not in metadata.get("reports", {})]
    logging.info(f"Discovered {len(report_urls)} report URLs, {len(new_urls)} unprocessed.")

    if not new_urls:
        logging.info("No new report URLs to process.")
        return

    for url in new_urls:
        report_data = scrape_and_convert_report(url)
        if report_data:
            metadata["reports"][url] = report_data
            save_metadata(METADATA_FILE, metadata)
        time.sleep(1)

    logging.info("Scraping process completed.")

if __name__ == "__main__":
    main() 
