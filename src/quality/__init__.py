"""
Quality assessment and scoring module.

This package provides:
- ContentQualityReport: Structured quality metrics
- validate_html_quality: Function to assess HTML quality
"""

from src.quality.scoring import (
    ContentQualityReport,
    validate_html_quality,
    calculate_quality_score,
)

__all__ = [
    "ContentQualityReport",
    "validate_html_quality",
    "calculate_quality_score",
]
