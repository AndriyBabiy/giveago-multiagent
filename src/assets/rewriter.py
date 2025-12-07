"""
URL Rewriter for rewriting asset URLs in HTML and CSS to local paths.

Transforms absolute URLs to relative local paths after assets are downloaded.
"""

import logging
import re
from typing import Dict, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class URLRewriter:
    """
    Rewrites URLs in HTML and CSS to point to local assets.

    Features:
    - HTML tag rewriting (link, script, img, etc.)
    - CSS url() and @import rewriting
    - Inline style rewriting
    - srcset attribute handling
    - Preserves URLs not in the mapping

    Example:
        >>> rewriter = URLRewriter()
        >>> mapping = {'https://example.com/style.css': 'css/style.abc123.css'}
        >>> html = '<link rel="stylesheet" href="https://example.com/style.css">'
        >>> rewritten = rewriter.rewrite_html(html, mapping, 'https://example.com')
        >>> print(rewritten)
        '<link rel="stylesheet" href="css/style.abc123.css">'
    """

    def __init__(self):
        """Initialize the URL rewriter."""
        pass

    def _normalize_url(self, url: str, base_url: str) -> str:
        """Normalize a URL to absolute form for matching."""
        if not url:
            return url

        url = url.strip()

        # Skip data URLs and anchors
        if url.startswith(('data:', '#', 'javascript:', 'mailto:')):
            return url

        # Handle protocol-relative URLs
        if url.startswith('//'):
            return 'https:' + url

        # Handle relative URLs
        if not url.startswith(('http://', 'https://')):
            return urljoin(base_url, url)

        return url

    def _find_replacement(self, url: str, base_url: str, url_mapping: Dict[str, str]) -> Optional[str]:
        """Find a replacement for a URL in the mapping."""
        normalized = self._normalize_url(url, base_url)

        # Direct match
        if normalized in url_mapping:
            return url_mapping[normalized]

        # Try without query string
        parsed = urlparse(normalized)
        clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if clean_url in url_mapping:
            return url_mapping[clean_url]

        # Try www/non-www variations
        for variant in self._get_www_variants(normalized):
            if variant in url_mapping:
                return url_mapping[variant]
            # Also try variant without query string
            parsed_variant = urlparse(variant)
            clean_variant = f"{parsed_variant.scheme}://{parsed_variant.netloc}{parsed_variant.path}"
            if clean_variant in url_mapping:
                return url_mapping[clean_variant]

        return None

    def _get_www_variants(self, url: str) -> list:
        """Generate www and non-www variants of a URL."""
        parsed = urlparse(url)
        variants = []

        if parsed.netloc.startswith('www.'):
            # Remove www
            non_www_netloc = parsed.netloc[4:]
            variants.append(f"{parsed.scheme}://{non_www_netloc}{parsed.path}")
            if parsed.query:
                variants.append(f"{parsed.scheme}://{non_www_netloc}{parsed.path}?{parsed.query}")
        else:
            # Add www
            www_netloc = f"www.{parsed.netloc}"
            variants.append(f"{parsed.scheme}://{www_netloc}{parsed.path}")
            if parsed.query:
                variants.append(f"{parsed.scheme}://{www_netloc}{parsed.path}?{parsed.query}")

        return variants

    def rewrite_html(
        self,
        html: str,
        url_mapping: Dict[str, str],
        base_url: str,
    ) -> str:
        """
        Rewrite all asset URLs in HTML to local paths.

        Args:
            html: Original HTML content
            url_mapping: Mapping of original URLs to local paths
            base_url: Base URL for resolving relative paths

        Returns:
            HTML with rewritten URLs
        """
        if not html or not url_mapping:
            return html

        soup = BeautifulSoup(html, 'lxml')
        replacements_made = 0

        # Rewrite <link> tags (CSS)
        for tag in soup.find_all('link', href=True):
            original = tag['href']
            replacement = self._find_replacement(original, base_url, url_mapping)
            if replacement:
                tag['href'] = replacement
                replacements_made += 1

        # Rewrite <script> tags
        for tag in soup.find_all('script', src=True):
            original = tag['src']
            replacement = self._find_replacement(original, base_url, url_mapping)
            if replacement:
                tag['src'] = replacement
                replacements_made += 1

        # Rewrite <img> tags
        for tag in soup.find_all('img'):
            # src attribute
            if tag.get('src'):
                original = tag['src']
                replacement = self._find_replacement(original, base_url, url_mapping)
                if replacement:
                    tag['src'] = replacement
                    replacements_made += 1

            # srcset attribute
            if tag.get('srcset'):
                tag['srcset'] = self._rewrite_srcset(tag['srcset'], url_mapping, base_url)

        # Rewrite <source> tags (for picture elements)
        for tag in soup.find_all('source'):
            if tag.get('src'):
                original = tag['src']
                replacement = self._find_replacement(original, base_url, url_mapping)
                if replacement:
                    tag['src'] = replacement
                    replacements_made += 1

            if tag.get('srcset'):
                tag['srcset'] = self._rewrite_srcset(tag['srcset'], url_mapping, base_url)

        # Rewrite background images in inline styles
        for tag in soup.find_all(style=True):
            original_style = tag['style']
            new_style = self._rewrite_inline_style(original_style, url_mapping, base_url)
            if new_style != original_style:
                tag['style'] = new_style
                replacements_made += 1

        # Rewrite <style> tags
        for tag in soup.find_all('style'):
            if tag.string:
                original = tag.string
                new_css = self.rewrite_css(original, url_mapping, base_url)
                if new_css != original:
                    tag.string = new_css

        # Rewrite favicon and other link types
        for tag in soup.find_all('link', rel=True):
            if tag.get('href') and any(r in tag.get('rel', []) for r in ['icon', 'shortcut', 'apple-touch-icon']):
                original = tag['href']
                replacement = self._find_replacement(original, base_url, url_mapping)
                if replacement:
                    tag['href'] = replacement
                    replacements_made += 1

        # Rewrite video/audio sources
        for tag in soup.find_all(['video', 'audio']):
            if tag.get('src'):
                original = tag['src']
                replacement = self._find_replacement(original, base_url, url_mapping)
                if replacement:
                    tag['src'] = replacement
                    replacements_made += 1

            if tag.get('poster'):
                original = tag['poster']
                replacement = self._find_replacement(original, base_url, url_mapping)
                if replacement:
                    tag['poster'] = replacement
                    replacements_made += 1

        logger.info(f"Rewrote {replacements_made} URLs in HTML")

        return str(soup)

    def _rewrite_srcset(
        self,
        srcset: str,
        url_mapping: Dict[str, str],
        base_url: str,
    ) -> str:
        """Rewrite URLs in srcset attribute."""
        if not srcset:
            return srcset

        parts = []
        for part in srcset.split(','):
            part = part.strip()
            if not part:
                continue

            # Split into URL and descriptor (e.g., "image.jpg 2x")
            tokens = part.split()
            if tokens:
                url = tokens[0]
                descriptor = ' '.join(tokens[1:]) if len(tokens) > 1 else ''

                replacement = self._find_replacement(url, base_url, url_mapping)
                if replacement:
                    url = replacement

                if descriptor:
                    parts.append(f"{url} {descriptor}")
                else:
                    parts.append(url)

        return ', '.join(parts)

    def _rewrite_inline_style(
        self,
        style: str,
        url_mapping: Dict[str, str],
        base_url: str,
    ) -> str:
        """Rewrite URLs in inline style attributes."""
        return self._rewrite_css_urls(style, url_mapping, base_url)

    def rewrite_css(
        self,
        css: str,
        url_mapping: Dict[str, str],
        base_url: str,
    ) -> str:
        """
        Rewrite URLs in CSS content.

        Handles:
        - url() references
        - @import statements

        Args:
            css: Original CSS content
            url_mapping: Mapping of original URLs to local paths
            base_url: Base URL for resolving relative paths

        Returns:
            CSS with rewritten URLs
        """
        if not css or not url_mapping:
            return css

        css = self._rewrite_css_urls(css, url_mapping, base_url)
        css = self._rewrite_css_imports(css, url_mapping, base_url)

        return css

    def _rewrite_css_urls(
        self,
        css: str,
        url_mapping: Dict[str, str],
        base_url: str,
    ) -> str:
        """Rewrite url() references in CSS."""

        def replace_url(match):
            full_match = match.group(0)
            url = match.group(1).strip('\'"')

            replacement = self._find_replacement(url, base_url, url_mapping)
            if replacement:
                return f'url("{replacement}")'
            return full_match

        pattern = r'url\([\'"]?([^\'"\)]+)[\'"]?\)'
        return re.sub(pattern, replace_url, css)

    def _rewrite_css_imports(
        self,
        css: str,
        url_mapping: Dict[str, str],
        base_url: str,
    ) -> str:
        """Rewrite @import statements in CSS."""

        def replace_import(match):
            full_match = match.group(0)
            url = match.group(1).strip('\'"')

            replacement = self._find_replacement(url, base_url, url_mapping)
            if replacement:
                return f'@import "{replacement}"'
            return full_match

        pattern = r'@import\s+[\'"]([^\'"\)]+)[\'"]'
        return re.sub(pattern, replace_import, css)
