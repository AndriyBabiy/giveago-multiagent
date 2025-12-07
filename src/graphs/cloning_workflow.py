"""
LangGraph Workflow for Website Cloning with Evaluator-Optimizer Loop.

This module implements the core multi-agent workflow using LangGraph.
The workflow follows an evaluator-optimizer pattern:

1. Scraper Agent: Extracts website content
2. Evaluator Agent: Assesses quality and completeness
3. Optimizer Agent: Generates improvements if quality is insufficient
4. Loop back to Scraper until quality threshold is met or max iterations reached
5. Asset Processor: Downloads assets and saves to local directory
"""

import asyncio
from typing import Annotated, TypedDict, Literal, Optional
import logging

from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import InMemorySaver

from src.agents.scraper import ScraperAgent
from src.agents.evaluator import EvaluatorAgent, WebsiteCloneQuality
from src.agents.optimizer import OptimizerAgent
from src.config import get_settings

logger = logging.getLogger(__name__)


# =============================================================================
# State Definition
# =============================================================================

class CloningState(TypedDict):
    """
    State for the website cloning workflow.

    This TypedDict defines all the state that flows through the LangGraph
    workflow. Each node can read from and write to this state.
    """

    # Message history for tracking workflow progress
    messages: Annotated[list, add_messages]

    # Target configuration
    target_url: str

    # Scraping results
    scraped_html: str
    stylesheets: list
    scripts: list
    images: list
    urls_visited: list

    # Quality assessment
    quality: dict  # Serialized WebsiteCloneQuality
    quality_score: float

    # Optimization tracking
    iteration: int
    feedback: str
    improved_prompt: str

    # Workflow control
    is_complete: bool
    final_result: str
    errors: list

    # Output configuration (set by caller)
    output_dir: str
    save_assets: bool

    # Output results
    output_path: str
    asset_mappings: dict


# =============================================================================
# Node Functions
# =============================================================================

async def scraper_node(state: CloningState) -> dict:
    """
    Scraper node: Extract content from the target website.

    This node uses the ScraperAgent to navigate to the target URL
    and extract all relevant content.
    """
    logger.info(f"Scraper node: Starting scrape of {state['target_url']}")

    scraper = ScraperAgent()

    try:
        result = await scraper.scrape(state["target_url"])

        return {
            "scraped_html": result.get("html", ""),
            "stylesheets": result.get("stylesheets", []),
            "scripts": result.get("scripts", []),
            "images": result.get("images", []),
            "urls_visited": result.get("urls_visited", []),
            "errors": result.get("errors", []),
            "messages": [{
                "role": "assistant",
                "content": f"Scraped {len(result.get('urls_visited', []))} pages, "
                           f"got {len(result.get('html', ''))} bytes of HTML"
            }],
        }
    except Exception as e:
        logger.error(f"Scraper error: {e}")
        return {
            "errors": [str(e)],
            "messages": [{"role": "assistant", "content": f"Scrape failed: {e}"}],
        }


def evaluator_node(state: CloningState) -> dict:
    """
    Evaluator node: Assess the quality of scraped content.

    This node uses the EvaluatorAgent to analyze the scraped HTML
    and produce a structured quality assessment.
    """
    logger.info(f"Evaluator node: Assessing quality (iteration {state['iteration']})")

    evaluator = EvaluatorAgent()

    try:
        result = evaluator.evaluate(
            html=state["scraped_html"],
            url=state["target_url"],
        )

        quality = result.quality
        settings = get_settings()

        # Determine if we're done
        is_complete = (
            quality.overall_score >= settings.min_quality_score or
            state["iteration"] >= settings.max_iterations
        )

        return {
            "quality": quality.model_dump(),
            "quality_score": quality.overall_score,
            "feedback": "; ".join(quality.recommendations),
            "is_complete": is_complete,
            "messages": [{
                "role": "assistant",
                "content": f"Quality score: {quality.overall_score:.2f}, "
                           f"issues: {len(quality.issues)}"
            }],
        }
    except Exception as e:
        logger.error(f"Evaluator error: {e}")
        return {
            "quality_score": 0.0,
            "is_complete": True,  # Stop on error
            "errors": state.get("errors", []) + [str(e)],
            "messages": [{"role": "assistant", "content": f"Evaluation failed: {e}"}],
        }


def router(state: CloningState) -> Literal["optimizer", "asset_processor"]:
    """
    Router: Decide whether to optimize or finish.

    Returns "optimizer" if quality is insufficient and we haven't
    reached max iterations. Returns "asset_processor" to proceed
    to asset processing and finalization otherwise.
    """
    if state["is_complete"]:
        logger.info(
            f"Workflow complete: score={state['quality_score']:.2f}, "
            f"iterations={state['iteration']}"
        )
        return "asset_processor"

    logger.info(
        f"Routing to optimizer: score={state['quality_score']:.2f} "
        f"< threshold, iteration={state['iteration']}"
    )
    return "optimizer"


def optimizer_node(state: CloningState) -> dict:
    """
    Optimizer node: Generate improvement strategy.

    This node uses the OptimizerAgent to analyze the evaluation
    feedback and generate an improved scraping strategy.
    """
    logger.info(f"Optimizer node: Generating improvements for iteration {state['iteration'] + 1}")

    optimizer = OptimizerAgent()

    try:
        # Reconstruct quality object
        quality = WebsiteCloneQuality(**state["quality"])

        result = optimizer.optimize(
            url=state["target_url"],
            issues=quality.issues,
            recommendations=quality.recommendations,
            previous_score=quality.overall_score,
            iteration=state["iteration"],
        )

        return {
            "iteration": state["iteration"] + 1,
            "improved_prompt": result.strategy.modified_task_prompt,
            "messages": [{
                "role": "system",
                "content": f"Optimization strategy: {', '.join(result.strategy.priority_actions[:3])}"
            }],
        }
    except Exception as e:
        logger.error(f"Optimizer error: {e}")
        return {
            "iteration": state["iteration"] + 1,
            "is_complete": True,  # Stop on error
            "errors": state.get("errors", []) + [str(e)],
            "messages": [{"role": "assistant", "content": f"Optimization failed: {e}"}],
        }


async def asset_processor_node(state: CloningState) -> dict:
    """
    Asset processor node: Download and save assets locally.

    This node downloads all CSS, JS, images, and other assets,
    rewrites URLs in the HTML, and saves everything to a local directory.
    """
    if not state.get("save_assets", False):
        logger.info("Skipping asset processing (save_assets=False)")
        return {
            "output_path": "",
            "asset_mappings": {},
        }

    logger.info("Asset processor node: Downloading and saving assets")

    try:
        from src.assets.downloader import AssetDownloader
        from src.assets.output import OutputManager

        settings = get_settings()
        output_dir = state.get("output_dir") or settings.output_dir

        # Create output manager
        output_manager = OutputManager(
            base_output_dir=output_dir,
            url=state["target_url"],
        )

        # Create downloader with output path
        downloader = AssetDownloader(
            output_dir=output_manager.get_output_path(),
        )

        # Download all assets
        download_result = await downloader.download_all(
            base_url=state["target_url"],
            stylesheets=state.get("stylesheets", []),
            scripts=state.get("scripts", []),
            images=state.get("images", []),
        )

        # Save HTML with rewritten URLs
        output_path = await output_manager.save_all(
            html=state["scraped_html"],
            download_result=download_result,
        )

        logger.info(f"Assets saved to {output_path}")

        return {
            "output_path": output_path,
            "asset_mappings": download_result.all_mappings,
            "messages": [{
                "role": "assistant",
                "content": f"Downloaded {download_result.download_count} assets to {output_path}"
            }],
        }

    except Exception as e:
        logger.error(f"Asset processor error: {e}")
        return {
            "output_path": "",
            "asset_mappings": {},
            "errors": state.get("errors", []) + [f"Asset processing failed: {e}"],
            "messages": [{
                "role": "assistant",
                "content": f"Asset processing failed: {e}"
            }],
        }


def finalize_node(state: CloningState) -> dict:
    """
    Finalize node: Prepare final result.

    This node runs at the end of the workflow to prepare
    the final output.
    """
    logger.info("Finalizing workflow result")

    output_msg = f"Cloning complete. Final quality: {state['quality_score']:.2f}"
    if state.get("output_path"):
        output_msg += f"\nSaved to: {state['output_path']}"

    return {
        "final_result": state["scraped_html"],
        "messages": [{
            "role": "assistant",
            "content": output_msg
        }],
    }


# =============================================================================
# Workflow Builder
# =============================================================================

def create_cloning_workflow(use_memory: bool = True, save_assets: bool = False):
    """
    Create the website cloning workflow graph.

    This function builds the LangGraph state machine that orchestrates
    the multi-agent cloning process.

    Args:
        use_memory: Whether to enable checkpointing for state persistence
        save_assets: Whether to include asset processing node

    Returns:
        Compiled LangGraph workflow
    """
    builder = StateGraph(CloningState)

    # Add nodes
    builder.add_node("scraper", scraper_node)
    builder.add_node("evaluator", evaluator_node)
    builder.add_node("optimizer", optimizer_node)
    builder.add_node("asset_processor", asset_processor_node)
    builder.add_node("finalize", finalize_node)

    # Wire the graph
    builder.add_edge(START, "scraper")
    builder.add_edge("scraper", "evaluator")
    builder.add_conditional_edges("evaluator", router)  # Routes to optimizer or asset_processor
    builder.add_edge("optimizer", "scraper")  # Loop back for optimization

    # Asset processing and finalization path
    builder.add_edge("asset_processor", "finalize")
    builder.add_edge("finalize", END)

    # Compile with optional checkpointing
    if use_memory:
        memory = InMemorySaver()
        graph = builder.compile(checkpointer=memory)
    else:
        graph = builder.compile()

    return graph


# =============================================================================
# Convenience Functions
# =============================================================================

async def clone_website(
    url: str,
    thread_id: str = None,
    use_memory: bool = True,
    save_assets: bool = False,
    output_dir: Optional[str] = None,
) -> CloningState:
    """
    Clone a website using the multi-agent workflow.

    This is the main entry point for website cloning. It creates
    the workflow graph and runs it to completion.

    Args:
        url: The URL to clone
        thread_id: Optional thread ID for session persistence
        use_memory: Whether to enable checkpointing
        save_assets: Whether to download assets and save locally
        output_dir: Custom output directory (uses settings default if None)

    Returns:
        Final workflow state with cloned content

    Example:
        >>> result = await clone_website("https://example.com")
        >>> print(f"Quality: {result['quality_score']}")
        >>> print(f"HTML size: {len(result['scraped_html'])} bytes")

        >>> # With asset saving
        >>> result = await clone_website("https://example.com", save_assets=True)
        >>> print(f"Saved to: {result['output_path']}")
    """
    logger.info(f"Starting website cloning workflow for {url}")

    graph = create_cloning_workflow(use_memory=use_memory, save_assets=save_assets)

    # Get default output dir from settings
    settings = get_settings()
    effective_output_dir = output_dir or settings.output_dir

    # Initial state
    initial_state = {
        "target_url": url,
        "messages": [],
        "scraped_html": "",
        "stylesheets": [],
        "scripts": [],
        "images": [],
        "urls_visited": [],
        "quality": {},
        "quality_score": 0.0,
        "iteration": 0,
        "feedback": "",
        "improved_prompt": "",
        "is_complete": False,
        "final_result": "",
        "errors": [],
        "output_dir": effective_output_dir,
        "save_assets": save_assets,
        "output_path": "",
        "asset_mappings": {},
    }

    # Config with thread ID
    config = {}
    if thread_id:
        config["configurable"] = {"thread_id": thread_id}

    # Run the workflow
    result = await graph.ainvoke(initial_state, config=config)

    logger.info(
        f"Website cloning completed: "
        f"score={result.get('quality_score', 0):.2f}, "
        f"iterations={result.get('iteration', 0)}"
    )

    if save_assets and result.get("output_path"):
        logger.info(f"Assets saved to: {result['output_path']}")

    return result


def clone_website_sync(url: str, **kwargs) -> CloningState:
    """
    Synchronous wrapper for clone_website.

    Args:
        url: The URL to clone
        **kwargs: Additional arguments passed to clone_website

    Returns:
        Final workflow state
    """
    return asyncio.run(clone_website(url, **kwargs))
