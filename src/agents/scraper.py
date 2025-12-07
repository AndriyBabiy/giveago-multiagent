"""
Scraper Agent using browser-use library.

This agent handles web scraping tasks using browser-use for intelligent
browser automation with vision capabilities. It supports stealth mode
for production websites and can extract HTML, CSS, and JavaScript.
"""

import asyncio
from typing import Any, Dict, Optional
import logging

from browser_use import Agent, Browser, Tools, ActionResult, BrowserSession

from src.agents.base import BaseAgent
from src.config import (
    get_settings,
    get_default_llm_config,
    get_browser_use_llm,
    BrowserConfig,
)
from src.cost_tracker import get_cost_tracker

logger = logging.getLogger(__name__)


class ScraperAgent(BaseAgent):
    """
    Web scraper agent using browser-use for intelligent automation.

    This agent:
    - Uses browser-use with vision capabilities for smart navigation
    - Supports stealth mode for production websites
    - Extracts complete HTML including CSS and JavaScript links
    - Handles dynamic content and JavaScript-rendered pages

    Example:
        >>> scraper = ScraperAgent()
        >>> result = await scraper.scrape("https://example.com")
        >>> print(result["html"][:100])
    """

    def __init__(
        self,
        name: str = "ScraperAgent",
        browser_config: Optional[BrowserConfig] = None,
        max_steps: int = 10,  # Reduced from 20 - extraction should complete in 5-7 steps
        max_actions_per_step: int = 10,
        use_vision: bool = True,
    ):
        """
        Initialize the scraper agent.

        Args:
            name: Agent name for logging
            browser_config: Browser configuration (uses settings if None)
            max_steps: Maximum steps for the agent to take
            max_actions_per_step: Maximum actions per step
            use_vision: Enable screenshot analysis for smarter navigation
        """
        super().__init__(
            name=name,
            description="Web scraper using browser-use for intelligent automation",
        )

        self.browser_config = browser_config or BrowserConfig.from_settings()
        self.max_steps = max_steps
        self.max_actions_per_step = max_actions_per_step
        self.use_vision = use_vision

        # Create custom tools for scraping
        self._tools = self._create_tools()

    def _create_tools(self) -> Tools:
        """Create custom tools for the scraper agent."""
        tools = Tools()

        @tools.action(description="Extract all CSS stylesheets from current page")
        async def extract_stylesheets(browser_session: BrowserSession) -> str:
            """Extract all CSS stylesheet URLs from the page."""
            page = await browser_session.must_get_current_page()
            styles = await page.evaluate('''
                () => Array.from(document.styleSheets)
                    .map(s => s.href)
                    .filter(Boolean)
            ''')
            return ActionResult(extracted_content=str(styles))

        @tools.action(description="Extract all JavaScript sources from current page")
        async def extract_scripts(browser_session: BrowserSession) -> str:
            """Extract all JavaScript source URLs from the page."""
            page = await browser_session.must_get_current_page()
            scripts = await page.evaluate('''
                () => Array.from(document.scripts)
                    .map(s => s.src)
                    .filter(Boolean)
            ''')
            return ActionResult(extracted_content=str(scripts))

        @tools.action(description="Get complete HTML of current page - CALL THIS ONCE then stop extraction")
        async def get_full_html(browser_session: BrowserSession) -> str:
            """Get the complete HTML content of the current page."""
            page = await browser_session.must_get_current_page()
            # Use evaluate() with arrow function format as per browser-use API
            html = await page.evaluate('() => document.documentElement.outerHTML')
            html_size = len(html)

            # CRITICAL: Don't put full HTML in LLM context - it causes token overflow
            # Use include_in_memory=False to only include in extracted_content
            # The actual HTML is retrieved from history.extracted_content() later
            return ActionResult(
                extracted_content=html,
                include_in_memory=False,  # Don't keep in LLM conversation history
            )

        @tools.action(description="Extract all images from current page")
        async def extract_images(browser_session: BrowserSession) -> str:
            """Extract all image URLs from the page including srcset and background images."""
            page = await browser_session.must_get_current_page()
            images = await page.evaluate('''
                () => {
                    const urls = new Set();

                    // Regular img src
                    document.querySelectorAll('img[src]').forEach(img => {
                        if (img.src) urls.add(img.src);
                    });

                    // img srcset
                    document.querySelectorAll('img[srcset]').forEach(img => {
                        img.srcset.split(',').forEach(src => {
                            const url = src.trim().split(' ')[0];
                            if (url) urls.add(url);
                        });
                    });

                    // source srcset (picture elements)
                    document.querySelectorAll('source[srcset]').forEach(source => {
                        source.srcset.split(',').forEach(src => {
                            const url = src.trim().split(' ')[0];
                            if (url) urls.add(url);
                        });
                    });

                    // Background images in inline styles
                    document.querySelectorAll('[style*="background"]').forEach(el => {
                        const match = el.style.backgroundImage.match(/url\\(['\"]?([^'\"\\)]+)['\"]?\\)/);
                        if (match && match[1]) urls.add(match[1]);
                    });

                    // Favicon and other link icons
                    document.querySelectorAll('link[rel*="icon"]').forEach(link => {
                        if (link.href) urls.add(link.href);
                    });

                    return Array.from(urls).filter(u => !u.startsWith('data:'));
                }
            ''')
            return ActionResult(extracted_content=str(images))

        @tools.action(description="Extract all assets (CSS, JS, images, fonts) from current page")
        async def extract_all_assets(browser_session: BrowserSession) -> str:
            """Extract all asset URLs from the page in one comprehensive action."""
            page = await browser_session.must_get_current_page()
            assets = await page.evaluate('''
                () => {
                    const result = {
                        stylesheets: [],
                        scripts: [],
                        images: [],
                        fonts: [],
                        other: []
                    };

                    // Stylesheets
                    document.querySelectorAll('link[rel="stylesheet"]').forEach(link => {
                        if (link.href) result.stylesheets.push(link.href);
                    });
                    Array.from(document.styleSheets).forEach(ss => {
                        if (ss.href) result.stylesheets.push(ss.href);
                    });

                    // Scripts
                    document.querySelectorAll('script[src]').forEach(script => {
                        if (script.src) result.scripts.push(script.src);
                    });

                    // Images (comprehensive)
                    const imageUrls = new Set();
                    document.querySelectorAll('img[src]').forEach(img => {
                        if (img.src) imageUrls.add(img.src);
                    });
                    document.querySelectorAll('img[srcset], source[srcset]').forEach(el => {
                        el.srcset.split(',').forEach(src => {
                            const url = src.trim().split(' ')[0];
                            if (url) imageUrls.add(url);
                        });
                    });
                    document.querySelectorAll('link[rel*="icon"]').forEach(link => {
                        if (link.href) imageUrls.add(link.href);
                    });
                    result.images = Array.from(imageUrls).filter(u => !u.startsWith('data:'));

                    // Preload fonts
                    document.querySelectorAll('link[rel="preload"][as="font"]').forEach(link => {
                        if (link.href) result.fonts.push(link.href);
                    });

                    return JSON.stringify(result);
                }
            ''')
            # Keep assets JSON in memory as it's small and useful for context
            return ActionResult(extracted_content=assets)

        @tools.action(description="Wait for page to fully load")
        async def wait_for_load(browser_session: BrowserSession) -> str:
            """Wait for the page to fully load including dynamic content."""
            import asyncio
            # Browser-use handles load state automatically, but we can add a small delay
            # for dynamic content to settle
            await asyncio.sleep(2)
            return ActionResult(extracted_content="Page fully loaded")

        return tools

    def process(self, task: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Process a scraping task synchronously.

        This wraps the async scrape method for sync usage.

        Args:
            task: URL to scrape or task description
            context: Optional context with additional instructions

        Returns:
            Dictionary with scraped content and metadata
        """
        url = task
        if context and "url" in context:
            url = context["url"]

        return asyncio.run(self.scrape(url))

    async def scrape(self, url: str) -> Dict[str, Any]:
        """
        Scrape a website and extract its content.

        This is the main async scraping method that:
        1. Creates a browser with stealth configuration
        2. Navigates to the URL
        3. Extracts HTML, CSS, and JavaScript
        4. Returns structured results

        Args:
            url: The URL to scrape

        Returns:
            Dictionary containing:
            - html: Complete HTML content
            - stylesheets: List of CSS URLs
            - scripts: List of JS URLs
            - images: List of image URLs
            - urls_visited: All URLs visited during scraping
            - success: Whether scraping was successful
            - errors: Any errors encountered
        """
        logger.info(f"Starting scrape of {url}")

        # Create browser with stealth config
        browser = Browser(**self.browser_config.to_browser_kwargs())

        # Get LLM for the agent
        llm_config = get_default_llm_config()
        llm = get_browser_use_llm(llm_config)

        # Create the browser-use agent with clear, concise task
        # NOTE: Keep prompt short to avoid wasting tokens
        task_prompt = f"""Navigate to {url} and extract website content.

REQUIRED STEPS (do each ONCE, in order):
1. wait_for_load - wait for page to load
2. scroll down 5 pages to trigger lazy content
3. wait_for_load - wait again after scroll
4. get_full_html - extract complete HTML (CALL ONCE ONLY)
5. extract_all_assets - get CSS/JS/image URLs

STOP after completing step 5. Do NOT repeat extraction steps.
SUCCESS = all 5 steps completed once."""

        # Get timeout settings
        settings = get_settings()

        agent = Agent(
            task=task_prompt,
            llm=llm,
            browser_session=browser,
            tools=self._tools,
            max_actions_per_step=self.max_actions_per_step,
            max_failures=3,
            use_vision=self.use_vision,
            step_timeout=settings.step_timeout,  # Use configured timeout
        )

        try:
            # Run the agent
            history = await agent.run(max_steps=self.max_steps)

            # Extract results from history
            result = {
                "html": "",
                "stylesheets": [],
                "scripts": [],
                "images": [],
                "urls_visited": history.urls(),
                "success": history.is_successful() or False,
                "errors": history.errors(),
                "steps_taken": history.number_of_steps(),
            }

            # Parse extracted content
            extracted = history.extracted_content()
            for content in extracted:
                if isinstance(content, str):
                    if content.startswith("<!DOCTYPE") or content.startswith("<html"):
                        result["html"] = content
                    elif content.startswith("{"):
                        # Parse JSON assets output from extract_all_assets
                        try:
                            import json
                            assets = json.loads(content)
                            if isinstance(assets, dict):
                                if "stylesheets" in assets:
                                    result["stylesheets"] = assets["stylesheets"]
                                if "scripts" in assets:
                                    result["scripts"] = assets["scripts"]
                                if "images" in assets:
                                    result["images"] = assets["images"]
                                logger.debug(f"Parsed assets: {len(result['stylesheets'])} CSS, {len(result['scripts'])} JS, {len(result['images'])} images")
                        except json.JSONDecodeError:
                            pass
                    elif content.startswith("[") and "css" in content.lower():
                        # Parse stylesheet list (legacy format)
                        try:
                            import ast
                            result["stylesheets"] = ast.literal_eval(content)
                        except Exception:
                            pass

            # Get final HTML if not captured
            if not result["html"]:
                result["html"] = history.final_result() or ""

            # Track token usage and cost from browser-use agent
            tracker = get_cost_tracker()
            llm_config = get_default_llm_config()
            try:
                # browser-use history has token_usage() method
                usage = history.total_tokens()
                if usage:
                    # Estimate split between input/output (browser-use gives total)
                    # Rough estimate: 70% input, 30% output for agent tasks
                    total_tokens = usage
                    input_tokens = int(total_tokens * 0.7)
                    output_tokens = total_tokens - input_tokens
                    tracker.record_usage(
                        model=llm_config.model,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                        agent="ScraperAgent",
                    )
            except Exception as e:
                logger.debug(f"Could not track browser-use token usage: {e}")

            logger.info(
                f"Scrape completed: {result['steps_taken']} steps, "
                f"success={result['success']}"
            )

            return result

        finally:
            await browser.kill()

    async def arun(self, task: str, **kwargs) -> Dict[str, Any]:
        """Async run method for the scraper."""
        url = task
        if kwargs and "url" in kwargs:
            url = kwargs["url"]
        return await self.scrape(url)
