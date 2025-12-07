"""
Quality Scoring Module for HTML Content Assessment.

This module provides functions and models for assessing the quality
of scraped HTML content. It uses heuristics and structural analysis
to determine how complete and accurate the scrape was.
"""

import re
from typing import Optional

from pydantic import BaseModel, Field
from bs4 import BeautifulSoup


class ContentQualityReport(BaseModel):
    """
    Detailed quality report for scraped HTML content.

    This model captures various quality metrics that can be used
    to determine if a scrape was successful and complete.
    """

    # Size metrics
    html_size_bytes: int = Field(description="Total size of HTML in bytes")
    tag_count: int = Field(description="Number of HTML tags found")
    text_length: int = Field(default=0, description="Length of visible text content")

    # Structure checks
    has_doctype: bool = Field(description="Whether HTML has DOCTYPE declaration")
    has_html_tag: bool = Field(description="Whether root html tag exists")
    has_head: bool = Field(description="Whether head section exists")
    has_body: bool = Field(description="Whether body section exists")
    has_title: bool = Field(description="Whether title tag exists")

    # Content metrics
    heading_count: int = Field(default=0, description="Number of heading tags (h1-h6)")
    paragraph_count: int = Field(default=0, description="Number of paragraph tags")
    image_count: int = Field(description="Number of img tags")
    link_count: int = Field(default=0, description="Number of anchor tags")

    # Asset metrics
    css_count: int = Field(description="Number of CSS stylesheet links")
    js_count: int = Field(description="Number of script tags")
    inline_style_count: int = Field(default=0, description="Number of inline style tags")

    # Semantic elements
    has_nav: bool = Field(default=False, description="Whether nav element exists")
    has_main: bool = Field(default=False, description="Whether main element exists")
    has_footer: bool = Field(default=False, description="Whether footer element exists")

    # Error indicators
    broken_html: bool = Field(description="Whether HTML structure appears broken")
    error_detected: bool = Field(description="Whether error indicators found")
    captcha_detected: bool = Field(default=False, description="Whether CAPTCHA detected")
    blocked_detected: bool = Field(default=False, description="Whether blocking detected")

    # Overall score
    quality_score: float = Field(ge=0, le=1, description="Overall quality score 0-1")

    @property
    def is_acceptable(self) -> bool:
        """Check if quality meets minimum threshold (0.7)."""
        return self.quality_score >= 0.7

    @property
    def is_excellent(self) -> bool:
        """Check if quality is excellent (0.9+)."""
        return self.quality_score >= 0.9


def validate_html_quality(
    html: str,
    expected_min_size: int = 500,
) -> ContentQualityReport:
    """
    Validate HTML content quality and generate a detailed report.

    This function analyzes the HTML structure, content, and assets
    to produce a quality score and detailed report.

    Args:
        html: The HTML content to validate
        expected_min_size: Minimum expected size in bytes

    Returns:
        ContentQualityReport with detailed quality metrics

    Example:
        >>> report = validate_html_quality(html_content)
        >>> if report.is_acceptable:
        ...     print("Quality is acceptable!")
        >>> print(f"Score: {report.quality_score}")
    """
    soup = BeautifulSoup(html, "html.parser")
    html_lower = html.lower()

    # Size and structure metrics
    html_size = len(html)
    tag_count = len(soup.find_all())

    # Get visible text
    for element in soup(["script", "style", "noscript"]):
        element.decompose()
    text = soup.get_text(separator=" ", strip=True)
    text_length = len(text)

    # Structure checks
    has_doctype = html.strip().lower().startswith("<!doctype")
    has_html = soup.html is not None
    has_head = soup.head is not None
    has_body = soup.body is not None
    has_title = soup.title is not None

    # Re-parse for accurate counts (we modified soup above)
    soup = BeautifulSoup(html, "html.parser")

    # Content counts
    headings = sum(len(soup.find_all(f"h{i}")) for i in range(1, 7))
    paragraphs = len(soup.find_all("p"))
    images = len(soup.find_all("img"))
    links = len(soup.find_all("a"))

    # Asset counts
    css_links = len(soup.find_all("link", rel="stylesheet"))
    scripts = len(soup.find_all("script"))
    inline_styles = len(soup.find_all("style"))

    # Semantic elements
    has_nav = soup.nav is not None
    has_main = soup.main is not None
    has_footer = soup.footer is not None

    # Error detection
    broken = "</html>" not in html_lower
    error_patterns = ["error", "exception", "500", "503"]
    error_detected = any(
        pattern in html_lower and len(html) < 2000
        for pattern in error_patterns
    )

    captcha_patterns = ["captcha", "recaptcha", "hcaptcha", "challenge-form"]
    captcha_detected = any(pattern in html_lower for pattern in captcha_patterns)

    blocked_patterns = [
        "access denied",
        "blocked",
        "forbidden",
        "rate limit",
        "too many requests",
    ]
    blocked_detected = any(pattern in html_lower for pattern in blocked_patterns)

    # Calculate quality score
    score = calculate_quality_score(
        html_size=html_size,
        expected_min_size=expected_min_size,
        text_length=text_length,
        has_title=has_title,
        has_body=has_body,
        heading_count=headings,
        paragraph_count=paragraphs,
        css_count=css_links,
        broken=broken,
        error_detected=error_detected,
        captcha_detected=captcha_detected,
        blocked_detected=blocked_detected,
    )

    return ContentQualityReport(
        html_size_bytes=html_size,
        tag_count=tag_count,
        text_length=text_length,
        has_doctype=has_doctype,
        has_html_tag=has_html,
        has_head=has_head,
        has_body=has_body,
        has_title=has_title,
        heading_count=headings,
        paragraph_count=paragraphs,
        image_count=images,
        link_count=links,
        css_count=css_links,
        js_count=scripts,
        inline_style_count=inline_styles,
        has_nav=has_nav,
        has_main=has_main,
        has_footer=has_footer,
        broken_html=broken,
        error_detected=error_detected,
        captcha_detected=captcha_detected,
        blocked_detected=blocked_detected,
        quality_score=score,
    )


def calculate_quality_score(
    html_size: int,
    expected_min_size: int = 500,
    text_length: int = 0,
    has_title: bool = False,
    has_body: bool = False,
    heading_count: int = 0,
    paragraph_count: int = 0,
    css_count: int = 0,
    broken: bool = False,
    error_detected: bool = False,
    captcha_detected: bool = False,
    blocked_detected: bool = False,
) -> float:
    """
    Calculate a quality score based on various metrics.

    The score starts at 100 and is reduced for missing elements
    or detected issues. The final score is normalized to 0-1.

    Args:
        html_size: Size of HTML in bytes
        expected_min_size: Minimum expected size
        text_length: Length of visible text
        has_title: Whether title exists
        has_body: Whether body exists
        heading_count: Number of headings
        paragraph_count: Number of paragraphs
        css_count: Number of CSS files
        broken: Whether HTML is broken
        error_detected: Whether errors found
        captcha_detected: Whether CAPTCHA found
        blocked_detected: Whether blocking detected

    Returns:
        Quality score from 0 to 1
    """
    score = 100

    # Size penalties
    if html_size < expected_min_size:
        score -= 30
    elif html_size < expected_min_size * 2:
        score -= 10

    # Structure penalties
    if not has_title:
        score -= 10
    if not has_body:
        score -= 20

    # Content penalties
    if heading_count == 0:
        score -= 10
    if paragraph_count == 0:
        score -= 10
    if text_length < 100:
        score -= 15

    # Asset penalties
    if css_count == 0:
        score -= 10

    # Error penalties
    if broken:
        score -= 25
    if error_detected:
        score -= 40
    if captcha_detected:
        score -= 50
    if blocked_detected:
        score -= 50

    # Normalize to 0-1
    return max(0, min(100, score)) / 100
