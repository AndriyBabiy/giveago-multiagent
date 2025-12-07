#!/usr/bin/env python3
"""
Example: Clone PostHog Website

This example demonstrates how to use the Multi-Agent Website Cloning System
to clone the PostHog website (https://posthog.com).

Usage:
    python examples/clone_posthog.py

Prerequisites:
    1. Run `make setup` to install dependencies
    2. Add your API keys to .env file
    3. Ensure at least one LLM provider is configured
"""

import asyncio
import logging
from pathlib import Path

# Add project root to path for imports
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.graphs.cloning_workflow import clone_website
from src.config import get_settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def main():
    """
    Main function to clone the PostHog website.
    """
    # Target URL
    url = "https://posthog.com"

    logger.info(f"Starting to clone: {url}")
    logger.info("This may take a few minutes...")

    # Get settings for reference
    settings = get_settings()
    logger.info(f"Using LLM provider: {settings.default_provider}")
    logger.info(f"Quality threshold: {settings.min_quality_score}")
    logger.info(f"Max iterations: {settings.max_iterations}")

    try:
        # Run the cloning workflow
        result = await clone_website(
            url=url,
            thread_id="posthog-example",
        )

        # Display results
        logger.info("=" * 50)
        logger.info("CLONING COMPLETE")
        logger.info("=" * 50)

        logger.info(f"Quality Score: {result.get('quality_score', 0):.2%}")
        logger.info(f"Iterations: {result.get('iteration', 0)}")
        logger.info(f"HTML Size: {len(result.get('scraped_html', ''))} bytes")
        logger.info(f"Pages Visited: {len(result.get('urls_visited', []))}")

        # Show quality details
        quality = result.get("quality", {})
        if quality:
            logger.info("\nQuality Details:")
            logger.info(f"  Completeness: {quality.get('completeness_score', 0):.2%}")
            logger.info(f"  Asset Coverage: {quality.get('asset_coverage', 0):.2%}")
            logger.info(f"  Structure Accuracy: {quality.get('structure_accuracy', 0):.2%}")

            if quality.get("issues"):
                logger.warning("\nIssues Found:")
                for issue in quality["issues"]:
                    logger.warning(f"  - {issue}")

        # Save the result
        output_dir = Path("output")
        output_dir.mkdir(exist_ok=True)

        html = result.get("scraped_html", "")
        if html:
            output_file = output_dir / "posthog_clone.html"
            output_file.write_text(html, encoding="utf-8")
            logger.info(f"\nSaved HTML to: {output_file}")

        # Show errors if any
        errors = result.get("errors", [])
        if errors:
            logger.warning("\nErrors encountered:")
            for error in errors:
                logger.warning(f"  - {error}")

        return result

    except Exception as e:
        logger.error(f"Cloning failed: {e}")
        raise


if __name__ == "__main__":
    result = asyncio.run(main())
