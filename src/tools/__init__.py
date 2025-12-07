"""
Tools package for the Multi-Agent Website Cloning System.

This package provides:
- ToolRegistry: Decorator-based tool registration system
- Web scraping tools for extracting content
"""

from src.tools.registry import ToolRegistry
from src.tools.web_tools import (
    extract_stylesheets,
    extract_scripts,
    extract_images,
    get_page_metadata,
)

__all__ = [
    "ToolRegistry",
    "extract_stylesheets",
    "extract_scripts",
    "extract_images",
    "get_page_metadata",
]
