import re
import logging
from urllib.parse import urlparse, urljoin

import requests
from bs4 import BeautifulSoup
from newspaper import Article
from playwright.sync_api import sync_playwright
from playwright_stealth import Stealth
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from config import (
    MIN_CONTENT_CHARS, SCRAPE_TIMEOUT_MS, PAYWALL_CHAR_THRESHOLD,
    NOISE_KEYWORDS, NOISE_DOMAINS,
)
from blacklist import BLACKLIST

logger = logging.getLogger(__name__)

# ─── URL Utilities ────────────────────────────────────────────────────────────


def validate_url(url: str) -> bool:
    """Return True if the URL has a valid scheme and netloc."""
    try:
        parsed = urlparse(url)
        return bool(parsed.scheme and parsed.netloc)
    except Exception:
        return False


def is_noise_url(url: str) -> bool:
    """Return True if a URL looks like a landing / login / category page."""
    parsed = urlparse(url)
    domain = parsed.netloc.lower()
    path   = parsed.path.lower()
    query  = parsed.query.lower()

    if any(nd in domain for nd in NOISE_DOMAINS):
        return True

    for seg in path.split('/'):
        if seg in NOISE_KEYWORDS:
            return True

    for kw in NOISE_KEYWORDS:
        if kw in query:
            return True

    # Homepages (no path) are almost always noise for specific assets
    if not path.strip('/'):
        return True

    return False


# ─── Playwright Scraper ───────────────────────────────────────────────────────

class SafeScraper:

    def __init__(self):
        self.pw      = None
        self.browser = None

    def start(self):
        if self.pw:
            return
        logger.info("Initializing browser...")
        try:
            self.pw      = sync_playwright().start()
            self.browser = self.pw.chromium.launch(headless=True)
        except Exception as e:
            logger.error(f"Failed to start browser: {e}")
            self.stop()
            raise

    def stop(self):
        if self.browser:
            self.browser.close()
        if self.pw:
            self.pw.stop()

    # Popup selectors to dismiss before scraping (most → least specific)
    POPUP_SELECTORS = [
        "[data-testid='announcement-close']",
        "button[aria-label='Close']",
        "button.announcement-close",
        ".modal-close",
        ".cookie-close",
        "button.close",
        "[class*='dismiss']",
        "[class*='modal'] [class*='close']",
        "[id*='cookie'] button",
        "[aria-label*='close' i]",
        "[aria-label*='dismiss' i]",
        "//button[contains(text(),'Stay here')]",
        "//button[contains(text(),'Got it')]",
        "//button[contains(text(),'Accept')]",
    ]

    def _dismiss_popups(self, page) -> None:
        for selector in self.POPUP_SELECTORS:
            try:
                el = page.query_selector(selector)
                if el and el.is_visible():
                    el.click(timeout=1500)
                    logger.info(f"  [POPUP-DISMISSED] Clicked: {selector}")
                    page.wait_for_timeout(500)
            except Exception:
                pass

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    def fetch(self, url: str) -> tuple[str, str]:
        """Fetch a URL and return (rendered_html, inner_text)."""
        page = self.browser.new_page()
        Stealth().apply_stealth_sync(page)
        try:
            page.set_extra_http_headers({
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            })
            page.goto(url, wait_until="domcontentloaded", timeout=SCRAPE_TIMEOUT_MS)

            # SPAs need a moment to render their main content
            if any(domain in url for domain in ["quixel.com", "fab.com"]):
                logger.info(f"  [SPA-DETECTOR] Waiting 2s for {url}...")
                page.wait_for_timeout(2000)

            self._dismiss_popups(page)

            html_content = page.content()
            try:
                inner_text = page.inner_text("body") or ""
            except Exception:
                inner_text = ""

            return html_content, inner_text
        finally:
            page.close()


# ─── Module-level scraper singleton ──────────────────────────────────────────

scraper_instance = SafeScraper()


# ─── Article Scraping ─────────────────────────────────────────────────────────

def scrape_article(url: str) -> dict:
    """
    Fetch and parse a URL.  Returns a result dict:
      { url, content, preview_image_url, error }
    """
    domain = urlparse(url).netloc

    if BLACKLIST.is_blocked(domain):
        return {"url": url, "content": None, "error": "blacklisted"}

    try:
        html_content, inner_rendered_text = scraper_instance.fetch(url)

        article = Article(url)
        article.set_html(html_content)
        try:
            article.parse()
        except Exception as parse_err:
            logger.warning(f"Parse error for {url}: {parse_err}")
            article.text = ""

        # Fallback: if newspaper found nothing, use Playwright inner_text
        if not article.text or len(article.text) < 100:
            logger.info(
                f"  [FALLBACK] Using inner_text for {url} "
                f"({len(inner_rendered_text)} chars)"
            )
            article.text = re.sub(r'\s+', ' ', inner_rendered_text).strip()

        char_count = len(article.text or "")
        BLACKLIST.record_failure(domain, zero_chars=(char_count == 0))

        # Extract the best preview image with priority: OG > Twitter > first <img>
        preview_image_url = None
        soup = BeautifulSoup(html_content, 'html.parser')

        og_image = soup.find('meta', property='og:image')
        if og_image and og_image.get('content'):
            preview_image_url = og_image['content']
        else:
            twitter_image = soup.find('meta', attrs={'name': 'twitter:image'})
            if twitter_image and twitter_image.get('content'):
                preview_image_url = twitter_image['content']
            else:
                for img in soup.find_all('img'):
                    src = img.get('src')
                    if src and not src.startswith('data:') and '.svg' not in src.lower():
                        preview_image_url = urljoin(url, src)
                        break

        if char_count < MIN_CONTENT_CHARS and not preview_image_url:
            return {
                "url":               url,
                "content":           None,
                "preview_image_url": None,
                "error":             f"too_short ({char_count} chars) and no image",
            }

        return {
            "url":               url,
            "content":           article.text,
            "preview_image_url": preview_image_url,
            "error":             None,
        }

    except Exception as e:
        logger.warning(f"Scraping failed for {url}: {e}")
        return {
            "url":               url,
            "content":           None,
            "preview_image_url": None,
            "error":             str(e)[:100],
        }
