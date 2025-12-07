"""
Web Scraping Tools for the Multi-Agent System.

This module provides standalone web scraping utility functions that can be
used by agents or registered as tools. These are lower-level utilities
that work directly with Playwright pages.
"""

from typing import Any, Dict, List
import logging
import re

from bs4 import BeautifulSoup

from src.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


# =============================================================================
# Playwright-based extraction tools (for use with browser-use)
# =============================================================================

@ToolRegistry.register(
    "extract_stylesheets",
    description="Extract all CSS stylesheet URLs from a page",
    category="web",
)
async def extract_stylesheets(page: Any) -> List[str]:
    """
    Extract all CSS stylesheet URLs from a Playwright page.

    Args:
        page: Playwright page object

    Returns:
        List of stylesheet URLs
    """
    styles = await page.evaluate('''
        () => Array.from(document.styleSheets)
            .map(s => s.href)
            .filter(Boolean)
    ''')
    return styles


@ToolRegistry.register(
    "extract_scripts",
    description="Extract all JavaScript source URLs from a page",
    category="web",
)
async def extract_scripts(page: Any) -> List[str]:
    """
    Extract all JavaScript source URLs from a Playwright page.

    Args:
        page: Playwright page object

    Returns:
        List of script source URLs
    """
    scripts = await page.evaluate('''
        () => Array.from(document.scripts)
            .map(s => s.src)
            .filter(Boolean)
    ''')
    return scripts


@ToolRegistry.register(
    "extract_images",
    description="Extract all image URLs from a page",
    category="web",
)
async def extract_images(page: Any) -> List[str]:
    """
    Extract all image URLs from a Playwright page.

    Args:
        page: Playwright page object

    Returns:
        List of image URLs
    """
    images = await page.evaluate('''
        () => Array.from(document.images)
            .map(img => img.src)
            .filter(Boolean)
    ''')
    return images


@ToolRegistry.register(
    "get_page_metadata",
    description="Extract metadata (title, description, etc.) from a page",
    category="web",
)
async def get_page_metadata(page: Any) -> Dict[str, str]:
    """
    Extract page metadata including title, description, and Open Graph tags.

    Args:
        page: Playwright page object

    Returns:
        Dictionary with metadata fields
    """
    metadata = await page.evaluate('''
        () => {
            const getMeta = (name) => {
                const el = document.querySelector(`meta[name="${name}"], meta[property="${name}"]`);
                return el ? el.content : '';
            };
            return {
                title: document.title || '',
                description: getMeta('description'),
                ogTitle: getMeta('og:title'),
                ogDescription: getMeta('og:description'),
                ogImage: getMeta('og:image'),
                canonical: document.querySelector('link[rel="canonical"]')?.href || '',
                language: document.documentElement.lang || '',
            };
        }
    ''')
    return metadata


@ToolRegistry.register(
    "extract_links",
    description="Extract all links from a page",
    category="web",
)
async def extract_links(page: Any) -> List[Dict[str, str]]:
    """
    Extract all links from a Playwright page.

    Args:
        page: Playwright page object

    Returns:
        List of dictionaries with 'href' and 'text' keys
    """
    links = await page.evaluate('''
        () => Array.from(document.querySelectorAll('a[href]'))
            .map(a => ({
                href: a.href,
                text: a.textContent?.trim() || ''
            }))
            .filter(link => link.href && !link.href.startsWith('javascript:'))
    ''')
    return links


# =============================================================================
# BeautifulSoup-based tools (for HTML string processing)
# =============================================================================

@ToolRegistry.register(
    "parse_html_structure",
    description="Parse HTML and extract structural information",
    category="parsing",
)
def parse_html_structure(html: str) -> Dict[str, Any]:
    """
    Parse HTML string and extract structural information.

    Args:
        html: HTML content as string

    Returns:
        Dictionary with structural analysis
    """
    soup = BeautifulSoup(html, "html.parser")

    return {
        "has_doctype": html.strip().lower().startswith("<!doctype"),
        "has_html_tag": soup.html is not None,
        "has_head": soup.head is not None,
        "has_body": soup.body is not None,
        "has_title": soup.title is not None,
        "title_text": soup.title.string if soup.title else "",
        "heading_count": {
            f"h{i}": len(soup.find_all(f"h{i}")) for i in range(1, 7)
        },
        "paragraph_count": len(soup.find_all("p")),
        "image_count": len(soup.find_all("img")),
        "link_count": len(soup.find_all("a")),
        "script_count": len(soup.find_all("script")),
        "style_count": len(soup.find_all("style")),
        "stylesheet_links": len(soup.find_all("link", rel="stylesheet")),
        "semantic_elements": {
            "header": len(soup.find_all("header")),
            "nav": len(soup.find_all("nav")),
            "main": len(soup.find_all("main")),
            "article": len(soup.find_all("article")),
            "section": len(soup.find_all("section")),
            "aside": len(soup.find_all("aside")),
            "footer": len(soup.find_all("footer")),
        },
    }


@ToolRegistry.register(
    "extract_text_content",
    description="Extract visible text content from HTML",
    category="parsing",
)
def extract_text_content(html: str, max_length: int = 10000) -> str:
    """
    Extract visible text content from HTML.

    Args:
        html: HTML content as string
        max_length: Maximum length of returned text

    Returns:
        Extracted text content
    """
    soup = BeautifulSoup(html, "html.parser")

    # Remove script and style elements
    for element in soup(["script", "style", "noscript"]):
        element.decompose()

    # Get text
    text = soup.get_text(separator=" ", strip=True)

    # Clean up whitespace
    text = re.sub(r"\s+", " ", text).strip()

    # Truncate if needed
    if len(text) > max_length:
        text = text[:max_length] + "..."

    return text


@ToolRegistry.register(
    "extract_css_urls",
    description="Extract CSS URLs from HTML string",
    category="parsing",
)
def extract_css_urls(html: str) -> List[str]:
    """
    Extract CSS stylesheet URLs from HTML string.

    Args:
        html: HTML content as string

    Returns:
        List of CSS URLs
    """
    soup = BeautifulSoup(html, "html.parser")
    urls = []

    # Get link stylesheet elements
    for link in soup.find_all("link", rel="stylesheet"):
        href = link.get("href")
        if href:
            urls.append(href)

    return urls


@ToolRegistry.register(
    "extract_js_urls",
    description="Extract JavaScript URLs from HTML string",
    category="parsing",
)
def extract_js_urls(html: str) -> List[str]:
    """
    Extract JavaScript source URLs from HTML string.

    Args:
        html: HTML content as string

    Returns:
        List of JavaScript URLs
    """
    soup = BeautifulSoup(html, "html.parser")
    urls = []

    for script in soup.find_all("script", src=True):
        src = script.get("src")
        if src:
            urls.append(src)

    return urls


@ToolRegistry.register(
    "check_for_blockers",
    description="Check for common blocking indicators in HTML",
    category="validation",
)
def check_for_blockers(html: str) -> Dict[str, bool]:
    """
    Check for common indicators that scraping was blocked.

    Args:
        html: HTML content as string

    Returns:
        Dictionary indicating various blocking conditions
    """
    html_lower = html.lower()

    return {
        "captcha_detected": any(
            indicator in html_lower
            for indicator in ["captcha", "recaptcha", "hcaptcha", "challenge"]
        ),
        "blocked_message": any(
            indicator in html_lower
            for indicator in [
                "access denied",
                "blocked",
                "forbidden",
                "rate limit",
                "too many requests",
            ]
        ),
        "cloudflare_challenge": "cf-browser-verification" in html_lower
        or "cloudflare" in html_lower,
        "login_required": any(
            indicator in html_lower
            for indicator in ["login required", "sign in to continue", "please log in"]
        ),
        "javascript_required": "enable javascript" in html_lower
        or "javascript is disabled" in html_lower,
        "empty_body": len(html.strip()) < 500,
    }
