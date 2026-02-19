import os
import requests
import logging
from urllib.parse import unquote
from pathlib import Path

LOGGER = logging.getLogger(__name__)

def normalize_pdf_url(url):
    """
    Normalize known URL patterns before download.
    """
    if 'github.com' in url and '/blob/' in url:
        return url.replace('github.com', 'raw.githubusercontent.com').replace('/blob/', '/')
    return url


def derive_filename(url, fallback_name=None):
    """
    Build filename from URL; fallback to a deterministic name when needed.
    """
    filename = unquote(Path(url).name)
    if not filename:
        filename = fallback_name or "report.pdf"
    if not filename.lower().endswith(".pdf"):
        filename = f"{filename}.pdf"
    return filename


def download_pdf(url, download_dir, session=None, index=None, total=None):
    """
    Downloads one PDF URL to download_dir. Returns the saved file path string on success.
    """
    url = normalize_pdf_url(url)
    Path(download_dir).mkdir(exist_ok=True)

    filename = derive_filename(url)
    filepath = Path(download_dir) / filename

    prefix = ""
    if index is not None and total is not None:
        prefix = f"({index}/{total}) "

    if filepath.exists():
        LOGGER.info(f"File already exists, skipping: {filename}")
        print(f"{prefix}File already exists, skipping: {filename}")
        return str(filepath)

    LOGGER.info(f"Downloading {url} to {filepath}")
    print(f"{prefix}Downloading: {filename}")

    client = session or requests.Session()
    should_close = session is None
    try:
        response = client.get(url, stream=True, timeout=60)
        response.raise_for_status()
        with open(filepath, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        LOGGER.info(f"Successfully downloaded {filename}")
        return str(filepath)
    finally:
        if should_close:
            client.close()


def download_pdfs_from_file(link_file, download_dir):
    """
    Downloads PDFs from a file containing a list of URLs.
    """
    # Create the download directory if it doesn't exist
    Path(download_dir).mkdir(exist_ok=True)
    
    try:
        with open(link_file, 'r') as f:
            urls = [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        LOGGER.error(f"Link file not found: {link_file}")
        print(f"Error: link file not found: {link_file}")
        return

    LOGGER.info(f"Found {len(urls)} URLs to download.")
    print(f"Found {len(urls)} links to download.")

    for i, url in enumerate(urls):
        try:
            download_pdf(url, download_dir, index=i + 1, total=len(urls))

        except requests.exceptions.RequestException as e:
            LOGGER.error(f"Failed to download {url}: {e}")
            print(f"Failed to download {url}: {e}")
        except Exception as e:
            LOGGER.error(f"An error occurred while processing {url}: {e}")
            print(f"Error while processing {url}: {e}")

def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        filename='download.log',
        filemode='w'
    )
    link_file = 'certora_pdf_links.txt'
    download_dir = 'certora-report'
    download_pdfs_from_file(link_file, download_dir)
    print("\nAll download tasks are complete.")

if __name__ == "__main__":
    main() 
