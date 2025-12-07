"""
Tests for the quality scoring module.
"""

import pytest
from src.quality.scoring import (
    ContentQualityReport,
    validate_html_quality,
    calculate_quality_score,
)


class TestCalculateQualityScore:
    """Tests for the calculate_quality_score function."""

    def test_perfect_score_conditions(self):
        """Test that good conditions result in high score."""
        score = calculate_quality_score(
            html_size=5000,
            expected_min_size=500,
            text_length=1000,
            has_title=True,
            has_body=True,
            heading_count=5,
            paragraph_count=10,
            css_count=3,
            broken=False,
            error_detected=False,
            captcha_detected=False,
            blocked_detected=False,
        )
        assert score >= 0.9

    def test_low_score_for_empty_html(self):
        """Test that very small HTML gets low score."""
        score = calculate_quality_score(
            html_size=100,
            expected_min_size=500,
        )
        assert score < 0.7

    def test_captcha_detection_penalty(self):
        """Test that CAPTCHA detection heavily penalizes score."""
        score = calculate_quality_score(
            html_size=5000,
            captcha_detected=True,
        )
        assert score < 0.6

    def test_blocked_detection_penalty(self):
        """Test that blocking detection heavily penalizes score."""
        score = calculate_quality_score(
            html_size=5000,
            blocked_detected=True,
        )
        assert score < 0.6

    def test_broken_html_penalty(self):
        """Test that broken HTML penalizes score."""
        score = calculate_quality_score(
            html_size=5000,
            broken=True,
        )
        assert score < 0.8


class TestValidateHtmlQuality:
    """Tests for the validate_html_quality function."""

    def test_valid_html_structure(self):
        """Test that valid HTML gets good quality report."""
        html = """
        <!DOCTYPE html>
        <html>
        <head><title>Test Page</title></head>
        <body>
            <h1>Hello World</h1>
            <p>This is a test paragraph with some content.</p>
            <p>Another paragraph here.</p>
            <link rel="stylesheet" href="style.css">
        </body>
        </html>
        """
        report = validate_html_quality(html)

        assert report.has_doctype
        assert report.has_html_tag
        assert report.has_head
        assert report.has_body
        assert report.has_title
        assert report.heading_count >= 1
        assert report.paragraph_count >= 2
        assert report.css_count >= 1
        assert not report.broken_html
        assert report.quality_score > 0.5

    def test_minimal_html(self):
        """Test that minimal HTML gets low quality score."""
        html = "<html><body></body></html>"
        report = validate_html_quality(html)

        assert not report.has_title
        assert report.heading_count == 0
        assert report.paragraph_count == 0
        assert report.quality_score < 0.7

    def test_captcha_detection(self):
        """Test that CAPTCHA is detected in HTML."""
        html = """
        <html>
        <body>
            <div class="recaptcha-container">Please verify you are human</div>
        </body>
        </html>
        """
        report = validate_html_quality(html)

        assert report.captcha_detected
        assert report.quality_score < 0.5

    def test_blocked_detection(self):
        """Test that blocking is detected in HTML."""
        html = """
        <html>
        <body>
            <h1>Access Denied</h1>
            <p>You have been blocked from accessing this resource.</p>
        </body>
        </html>
        """
        report = validate_html_quality(html)

        assert report.blocked_detected
        assert report.quality_score < 0.5


class TestContentQualityReport:
    """Tests for the ContentQualityReport model."""

    def test_is_acceptable_threshold(self):
        """Test is_acceptable property."""
        report_good = ContentQualityReport(
            html_size_bytes=1000,
            tag_count=50,
            has_doctype=True,
            has_html_tag=True,
            has_head=True,
            has_body=True,
            has_title=True,
            image_count=5,
            css_count=2,
            js_count=3,
            broken_html=False,
            error_detected=False,
            quality_score=0.85,
        )
        assert report_good.is_acceptable

        report_bad = ContentQualityReport(
            html_size_bytes=100,
            tag_count=5,
            has_doctype=False,
            has_html_tag=False,
            has_head=False,
            has_body=False,
            has_title=False,
            image_count=0,
            css_count=0,
            js_count=0,
            broken_html=True,
            error_detected=True,
            quality_score=0.3,
        )
        assert not report_bad.is_acceptable

    def test_is_excellent_threshold(self):
        """Test is_excellent property."""
        report = ContentQualityReport(
            html_size_bytes=5000,
            tag_count=100,
            has_doctype=True,
            has_html_tag=True,
            has_head=True,
            has_body=True,
            has_title=True,
            image_count=10,
            css_count=5,
            js_count=5,
            broken_html=False,
            error_detected=False,
            quality_score=0.95,
        )
        assert report.is_excellent
