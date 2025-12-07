"""
Asset Downloader for downloading CSS, JavaScript, and images from websites.

Handles concurrent downloads, URL resolution, and retry logic.
"""

import asyncio
import hashlib
import logging
import os
import re
import ssl
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
from urllib.parse import urljoin, urlparse

import aiohttp
import aiofiles

# Try to use certifi for SSL certificates (fixes macOS SSL issues)
try:
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    # Fall back to default SSL context if certifi not available
    SSL_CONTEXT = ssl.create_default_context()
    # If still having issues, try with no verification (less secure but works)
    # SSL_CONTEXT = False

logger = logging.getLogger(__name__)


@dataclass
class DownloadResult:
    """Result of downloading all assets."""

    # Mapping of original URL -> local relative path
    css_mapping: Dict[str, str] = field(default_factory=dict)
    js_mapping: Dict[str, str] = field(default_factory=dict)
    image_mapping: Dict[str, str] = field(default_factory=dict)
    font_mapping: Dict[str, str] = field(default_factory=dict)

    # Failed downloads
    failed_urls: List[str] = field(default_factory=list)

    # Statistics
    total_bytes: int = 0
    download_count: int = 0

    @property
    def all_mappings(self) -> Dict[str, str]:
        """Get combined mapping of all assets."""
        return {
            **self.css_mapping,
            **self.js_mapping,
            **self.image_mapping,
            **self.font_mapping,
        }


class AssetDownloader:
    """
    Downloads website assets (CSS, JS, images, fonts) to local storage.

    Features:
    - Concurrent downloads with configurable limit
    - Automatic URL resolution (relative to absolute)
    - Hash-based file naming to avoid conflicts
    - Retry logic for failed downloads
    - Progress tracking

    Example:
        >>> downloader = AssetDownloader(output_dir="./output/example.com")
        >>> result = await downloader.download_all(
        ...     base_url="https://example.com",
        ...     stylesheets=["https://example.com/style.css"],
        ...     scripts=["https://example.com/app.js"],
        ...     images=["https://example.com/logo.png"],
        ... )
        >>> print(result.css_mapping)
        {'https://example.com/style.css': 'css/style.a1b2c3d4.css'}
    """

    def __init__(
        self,
        output_dir: str,
        max_concurrent: int = 10,
        timeout: int = 30,
        max_retries: int = 3,
    ):
        """
        Initialize the asset downloader.

        Args:
            output_dir: Base directory to save assets
            max_concurrent: Maximum concurrent downloads
            timeout: Request timeout in seconds
            max_retries: Maximum retry attempts for failed downloads
        """
        self.output_dir = output_dir
        self.max_concurrent = max_concurrent
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.max_retries = max_retries

        # Track downloaded URLs to avoid duplicates
        self._downloaded: Set[str] = set()

        # Semaphore for concurrent download limiting
        self._semaphore = asyncio.Semaphore(max_concurrent)

    def _get_file_extension(self, url: str, content_type: Optional[str] = None) -> str:
        """Determine file extension from URL or content type."""
        # Try URL first
        parsed = urlparse(url)
        path = parsed.path
        if '.' in path:
            ext = path.rsplit('.', 1)[-1].lower()
            if ext in {'css', 'js', 'png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'ico', 'woff', 'woff2', 'ttf', 'eot'}:
                return ext

        # Try content type
        if content_type:
            type_map = {
                'text/css': 'css',
                'application/javascript': 'js',
                'text/javascript': 'js',
                'image/png': 'png',
                'image/jpeg': 'jpg',
                'image/gif': 'gif',
                'image/svg+xml': 'svg',
                'image/webp': 'webp',
                'image/x-icon': 'ico',
                'font/woff': 'woff',
                'font/woff2': 'woff2',
                'font/ttf': 'ttf',
            }
            for mime, ext in type_map.items():
                if mime in content_type:
                    return ext

        return 'bin'

    def _generate_filename(self, url: str, extension: str) -> str:
        """Generate a unique filename based on URL hash."""
        # Get original filename if possible
        parsed = urlparse(url)
        original_name = os.path.basename(parsed.path) or 'file'

        # Remove existing extension
        if '.' in original_name:
            original_name = original_name.rsplit('.', 1)[0]

        # Clean filename
        original_name = re.sub(r'[^\w\-]', '_', original_name)[:50]

        # Add hash for uniqueness
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]

        return f"{original_name}.{url_hash}.{extension}"

    def _get_subdirectory(self, extension: str) -> str:
        """Get subdirectory based on file type."""
        if extension == 'css':
            return 'css'
        elif extension == 'js':
            return 'js'
        elif extension in {'png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'ico'}:
            return 'images'
        elif extension in {'woff', 'woff2', 'ttf', 'eot'}:
            return 'fonts'
        else:
            return 'assets'

    async def _download_single(
        self,
        session: aiohttp.ClientSession,
        url: str,
        base_url: str,
    ) -> Optional[tuple[str, str, bytes]]:
        """
        Download a single asset.

        Returns:
            Tuple of (url, local_path, content) or None if failed
        """
        # Skip if already downloaded
        if url in self._downloaded:
            return None

        # Resolve relative URLs
        if not url.startswith(('http://', 'https://', '//')):
            url = urljoin(base_url, url)
        elif url.startswith('//'):
            url = 'https:' + url

        # Skip data URLs
        if url.startswith('data:'):
            return None

        async with self._semaphore:
            for attempt in range(self.max_retries):
                try:
                    async with session.get(url) as response:
                        if response.status != 200:
                            logger.warning(f"Failed to download {url}: HTTP {response.status}")
                            continue

                        content = await response.read()
                        content_type = response.headers.get('content-type', '')

                        # Determine extension and path
                        ext = self._get_file_extension(url, content_type)
                        subdir = self._get_subdirectory(ext)
                        filename = self._generate_filename(url, ext)
                        local_path = f"{subdir}/{filename}"

                        self._downloaded.add(url)

                        return (url, local_path, content)

                except asyncio.TimeoutError:
                    logger.warning(f"Timeout downloading {url} (attempt {attempt + 1})")
                except Exception as e:
                    logger.warning(f"Error downloading {url}: {e} (attempt {attempt + 1})")

                if attempt < self.max_retries - 1:
                    await asyncio.sleep(1 * (attempt + 1))

        return None

    async def download_urls(
        self,
        session: aiohttp.ClientSession,
        urls: List[str],
        base_url: str,
    ) -> Dict[str, tuple[str, bytes]]:
        """
        Download multiple URLs concurrently.

        Returns:
            Dict mapping original URL to (local_path, content)
        """
        tasks = [
            self._download_single(session, url, base_url)
            for url in urls
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        mapping = {}
        for result in results:
            if isinstance(result, tuple) and result is not None:
                url, local_path, content = result
                mapping[url] = (local_path, content)

        return mapping

    async def download_all(
        self,
        base_url: str,
        stylesheets: List[str] = None,
        scripts: List[str] = None,
        images: List[str] = None,
        html_content: str = None,
    ) -> DownloadResult:
        """
        Download all assets from a website.

        Args:
            base_url: Base URL for resolving relative paths
            stylesheets: List of CSS URLs
            scripts: List of JavaScript URLs
            images: List of image URLs
            html_content: Optional HTML to extract additional assets from

        Returns:
            DownloadResult with all mappings and statistics
        """
        stylesheets = stylesheets or []
        scripts = scripts or []
        images = images or []

        result = DownloadResult()

        # Create output directories
        for subdir in ['css', 'js', 'images', 'fonts', 'assets']:
            os.makedirs(os.path.join(self.output_dir, subdir), exist_ok=True)

        # Setup session with common headers and SSL context
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
            'Accept': '*/*',
        }

        # Create connector with SSL context to fix macOS certificate issues
        connector = aiohttp.TCPConnector(ssl=SSL_CONTEXT)

        async with aiohttp.ClientSession(
            timeout=self.timeout,
            headers=headers,
            connector=connector,
        ) as session:
            # Download CSS files
            if stylesheets:
                logger.info(f"Downloading {len(stylesheets)} stylesheets...")
                css_results = await self.download_urls(session, stylesheets, base_url)

                for url, (local_path, content) in css_results.items():
                    # Save file
                    full_path = os.path.join(self.output_dir, local_path)
                    async with aiofiles.open(full_path, 'wb') as f:
                        await f.write(content)

                    result.css_mapping[url] = local_path
                    result.total_bytes += len(content)
                    result.download_count += 1

            # Download JavaScript files
            if scripts:
                logger.info(f"Downloading {len(scripts)} scripts...")
                js_results = await self.download_urls(session, scripts, base_url)

                for url, (local_path, content) in js_results.items():
                    full_path = os.path.join(self.output_dir, local_path)
                    async with aiofiles.open(full_path, 'wb') as f:
                        await f.write(content)

                    result.js_mapping[url] = local_path
                    result.total_bytes += len(content)
                    result.download_count += 1

            # Download images
            if images:
                logger.info(f"Downloading {len(images)} images...")
                img_results = await self.download_urls(session, images, base_url)

                for url, (local_path, content) in img_results.items():
                    full_path = os.path.join(self.output_dir, local_path)
                    async with aiofiles.open(full_path, 'wb') as f:
                        await f.write(content)

                    result.image_mapping[url] = local_path
                    result.total_bytes += len(content)
                    result.download_count += 1

        logger.info(
            f"Downloaded {result.download_count} assets "
            f"({result.total_bytes / 1024:.1f} KB)"
        )

        return result

    def extract_css_urls(self, css_content: str, base_url: str) -> List[str]:
        """Extract URLs from CSS content (url() and @import)."""
        urls = []

        # Match url() references
        url_pattern = r'url\([\'"]?([^\'"\)]+)[\'"]?\)'
        for match in re.finditer(url_pattern, css_content):
            url = match.group(1).strip()
            if not url.startswith('data:'):
                urls.append(urljoin(base_url, url))

        # Match @import
        import_pattern = r'@import\s+[\'"]([^\'"\)]+)[\'"]'
        for match in re.finditer(import_pattern, css_content):
            url = match.group(1).strip()
            urls.append(urljoin(base_url, url))

        return urls
