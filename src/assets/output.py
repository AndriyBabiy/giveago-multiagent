"""
Output Manager for organizing and saving cloned website content.

Creates proper directory structure and saves all assets.
"""

import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional
from urllib.parse import urlparse

import aiofiles

from src.assets.downloader import DownloadResult
from src.assets.rewriter import URLRewriter
from src.utils.sanitizer import sanitize_html, get_tracking_summary

logger = logging.getLogger(__name__)


@dataclass
class OutputManifest:
    """Manifest of all saved files."""

    url: str
    created_at: str
    files: Dict[str, str] = field(default_factory=dict)
    statistics: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "url": self.url,
            "created_at": self.created_at,
            "files": self.files,
            "statistics": self.statistics,
        }


class OutputManager:
    """
    Manages the output directory structure and file saving.

    Creates a structure like:
        output/example.com/
        ├── index.html
        ├── css/
        │   └── style.abc123.css
        ├── js/
        │   └── app.def456.js
        ├── images/
        │   └── logo.ghi789.png
        ├── fonts/
        └── manifest.json

    Example:
        >>> manager = OutputManager("./output", "https://example.com")
        >>> await manager.save_all(html, download_result)
        >>> print(manager.get_output_path())
        './output/example.com'
    """

    def __init__(
        self,
        base_output_dir: str,
        url: str,
        subdirectory: Optional[str] = None,
    ):
        """
        Initialize the output manager.

        Args:
            base_output_dir: Base directory for all outputs
            url: The original URL being cloned
            subdirectory: Optional custom subdirectory name
        """
        self.base_output_dir = base_output_dir
        self.url = url

        # Create subdirectory from domain
        if subdirectory:
            self.subdirectory = subdirectory
        else:
            parsed = urlparse(url)
            self.subdirectory = parsed.netloc.replace(':', '_')

        self.output_path = os.path.join(base_output_dir, self.subdirectory)

        self.rewriter = URLRewriter()
        self.manifest = OutputManifest(
            url=url,
            created_at=datetime.now().isoformat(),
        )

    def get_output_path(self) -> str:
        """Get the full output directory path."""
        return self.output_path

    def create_structure(self) -> None:
        """Create the output directory structure."""
        directories = [
            self.output_path,
            os.path.join(self.output_path, 'css'),
            os.path.join(self.output_path, 'js'),
            os.path.join(self.output_path, 'images'),
            os.path.join(self.output_path, 'fonts'),
            os.path.join(self.output_path, 'assets'),
        ]

        for directory in directories:
            os.makedirs(directory, exist_ok=True)

        logger.info(f"Created output structure at {self.output_path}")

    async def save_html(
        self,
        html: str,
        url_mapping: Dict[str, str],
        filename: str = "index.html",
        sanitize: bool = True,
    ) -> str:
        """
        Save HTML with rewritten URLs and optional tracking removal.

        Args:
            html: Original HTML content
            url_mapping: Mapping of original URLs to local paths
            filename: Output filename
            sanitize: Whether to remove tracking scripts/IDs

        Returns:
            Path to saved file
        """
        # Sanitize HTML to remove tracking scripts and analytics IDs
        if sanitize:
            tracking_before = get_tracking_summary(html)
            if tracking_before['total'] > 0:
                logger.info(f"Sanitizing HTML: found {tracking_before['total']} tracking elements")
            html = sanitize_html(html)
            tracking_after = get_tracking_summary(html)
            if tracking_before['total'] > tracking_after['total']:
                logger.info(f"Removed {tracking_before['total'] - tracking_after['total']} tracking elements")

        # Rewrite URLs in HTML
        rewritten_html = self.rewriter.rewrite_html(html, url_mapping, self.url)

        # Save to file
        output_file = os.path.join(self.output_path, filename)
        async with aiofiles.open(output_file, 'w', encoding='utf-8') as f:
            await f.write(rewritten_html)

        self.manifest.files[filename] = "text/html"
        logger.info(f"Saved HTML to {output_file}")

        return output_file

    async def save_manifest(self) -> str:
        """
        Save the manifest file.

        Returns:
            Path to manifest file
        """
        manifest_file = os.path.join(self.output_path, 'manifest.json')

        async with aiofiles.open(manifest_file, 'w', encoding='utf-8') as f:
            await f.write(json.dumps(self.manifest.to_dict(), indent=2))

        logger.info(f"Saved manifest to {manifest_file}")

        return manifest_file

    async def save_all(
        self,
        html: str,
        download_result: DownloadResult,
    ) -> str:
        """
        Save HTML and update manifest with download statistics.

        Note: Assets are already saved by AssetDownloader.
        This method saves the HTML with rewritten URLs and creates the manifest.

        Args:
            html: Original HTML content
            download_result: Result from AssetDownloader

        Returns:
            Path to output directory
        """
        # Create directory structure
        self.create_structure()

        # Get combined URL mapping
        url_mapping = download_result.all_mappings

        # Save rewritten HTML
        await self.save_html(html, url_mapping)

        # Update manifest with file information
        for category, mapping in [
            ('css', download_result.css_mapping),
            ('js', download_result.js_mapping),
            ('images', download_result.image_mapping),
            ('fonts', download_result.font_mapping),
        ]:
            for original_url, local_path in mapping.items():
                self.manifest.files[local_path] = original_url

        # Add statistics
        self.manifest.statistics = {
            'total_files': download_result.download_count + 1,  # +1 for HTML
            'total_bytes': download_result.total_bytes + len(html.encode('utf-8')),
            'css_files': len(download_result.css_mapping),
            'js_files': len(download_result.js_mapping),
            'image_files': len(download_result.image_mapping),
            'font_files': len(download_result.font_mapping),
            'failed_downloads': len(download_result.failed_urls),
        }

        # Save manifest
        await self.save_manifest()

        logger.info(
            f"Saved complete clone to {self.output_path} "
            f"({self.manifest.statistics['total_files']} files, "
            f"{self.manifest.statistics['total_bytes'] / 1024:.1f} KB)"
        )

        return self.output_path

    def get_index_path(self) -> str:
        """Get the path to the index.html file."""
        return os.path.join(self.output_path, 'index.html')
