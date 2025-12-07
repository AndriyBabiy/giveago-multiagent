"""
Optimizer Agent for improving scraping quality.

This agent takes evaluation feedback and generates improved instructions
for the scraper agent to get better results on the next iteration.
"""

from typing import Any, Dict, List, Optional
import logging

from pydantic import BaseModel, Field
from pydantic_ai import Agent

from src.agents.base import BaseAgent
from src.agents.evaluator import WebsiteCloneQuality
from src.config import get_default_llm_config
from src.cost_tracker import get_cost_tracker

logger = logging.getLogger(__name__)


# =============================================================================
# Pydantic Models for Optimizer Output
# =============================================================================

class OptimizationStrategy(BaseModel):
    """Structured optimization strategy for the next scraping iteration."""

    priority_actions: List[str] = Field(
        description="List of high-priority actions to take in order.",
    )
    wait_strategies: List[str] = Field(
        default_factory=list,
        description="Specific wait conditions to add (e.g., wait for selectors).",
    )
    scroll_actions: List[str] = Field(
        default_factory=list,
        description="Scroll actions to reveal lazy-loaded content.",
    )
    click_actions: List[str] = Field(
        default_factory=list,
        description="Elements to click to reveal hidden content.",
    )
    additional_pages: List[str] = Field(
        default_factory=list,
        description="Additional pages or links to visit.",
    )
    modified_task_prompt: str = Field(
        description="Updated task prompt for the scraper agent.",
    )


class OptimizationResult(BaseModel):
    """Complete optimization result."""

    strategy: OptimizationStrategy
    iteration: int
    previous_score: float
    target_score: float
    focus_areas: List[str] = Field(default_factory=list)


# =============================================================================
# Optimizer Agent
# =============================================================================

class OptimizerAgent(BaseAgent):
    """
    Optimization agent that improves scraping instructions based on feedback.

    This agent:
    - Analyzes evaluation feedback and issues
    - Generates specific improvement strategies
    - Creates updated task prompts for the scraper
    - Tracks optimization iterations

    Example:
        >>> optimizer = OptimizerAgent()
        >>> strategy = optimizer.optimize(quality, issues, iteration=1)
        >>> print(strategy.strategy.modified_task_prompt)
    """

    def __init__(
        self,
        name: str = "OptimizerAgent",
    ):
        """
        Initialize the optimizer agent.

        Args:
            name: Agent name for logging
        """
        super().__init__(
            name=name,
            description="Optimizes scraping strategy based on evaluation feedback",
        )

        # Get LLM configuration
        llm_config = get_default_llm_config()

        # Create Pydantic AI agent with structured output
        self._agent = Agent(
            llm_config.to_pydantic_ai_model_string(),
            output_type=OptimizationStrategy,
            instructions="""You are an expert at web scraping optimization.
            Given evaluation feedback about a website scraping attempt, generate
            a concrete optimization strategy.

            Focus on:
            - Addressing specific issues mentioned in the feedback
            - Adding wait conditions for dynamic content
            - Scrolling strategies for lazy-loaded content
            - Click actions to reveal hidden content
            - Following important links that may have been missed

            Your task prompt should be specific and actionable.""",
        )

    def process(self, task: str, context: Optional[Dict[str, Any]] = None) -> OptimizationResult:
        """
        Process an optimization task.

        Args:
            task: Feedback/issues to address
            context: Context with quality scores, iteration, etc.

        Returns:
            OptimizationResult with strategy
        """
        quality = None
        iteration = 1
        url = ""

        if context:
            quality = context.get("quality")
            iteration = context.get("iteration", 1)
            url = context.get("url", "")

        issues = [task] if task else []
        recommendations = []

        if quality and isinstance(quality, WebsiteCloneQuality):
            issues = quality.issues
            recommendations = quality.recommendations

        return self.optimize(
            url=url,
            issues=issues,
            recommendations=recommendations,
            previous_score=quality.overall_score if quality else 0.0,
            iteration=iteration,
        )

    def optimize(
        self,
        url: str = "",
        issues: List[str] = None,
        recommendations: List[str] = None,
        previous_score: float = 0.0,
        iteration: int = 1,
    ) -> OptimizationResult:
        """
        Generate optimization strategy based on feedback.

        Args:
            url: The URL being scraped
            issues: List of issues from evaluation
            recommendations: Recommendations from evaluator
            previous_score: Quality score from previous attempt
            iteration: Current iteration number

        Returns:
            OptimizationResult with detailed strategy
        """
        issues = issues or []
        recommendations = recommendations or []

        logger.info(
            f"Generating optimization strategy for iteration {iteration}, "
            f"previous_score={previous_score:.2f}"
        )

        # Calculate target score (aim for at least 0.9)
        target_score = max(0.9, previous_score + 0.1)

        # Prepare optimization prompt
        optimization_prompt = f"""
        The website scraping attempt for {url or 'the target URL'} achieved a
        quality score of {previous_score:.2f}. The target is {target_score:.2f}.

        This is iteration {iteration} of the optimization loop.

        Issues found:
        {chr(10).join(f'- {issue}' for issue in issues) if issues else '- No specific issues reported'}

        Recommendations from evaluator:
        {chr(10).join(f'- {rec}' for rec in recommendations) if recommendations else '- No specific recommendations'}

        Generate a concrete optimization strategy that addresses these issues.
        The modified_task_prompt should be a complete, specific instruction for
        the scraper agent that will improve the quality score.
        """

        # Run optimization
        result = self._agent.run_sync(optimization_prompt)
        strategy: OptimizationStrategy = result.output

        # Track token usage and cost
        tracker = get_cost_tracker()
        llm_config = get_default_llm_config()
        try:
            # Note: result.usage() is a method that returns Usage object
            # with input_tokens and output_tokens attributes
            usage = result.usage()
            if usage:
                tracker.record_usage(
                    model=llm_config.model,
                    input_tokens=usage.input_tokens or 0,
                    output_tokens=usage.output_tokens or 0,
                    agent="OptimizerAgent",
                )
        except Exception as e:
            logger.debug(f"Could not track optimizer token usage: {e}")

        # Determine focus areas based on issues
        focus_areas = []
        issue_text = " ".join(issues).lower()

        if "css" in issue_text or "style" in issue_text:
            focus_areas.append("CSS/Styling")
        if "javascript" in issue_text or "dynamic" in issue_text:
            focus_areas.append("JavaScript/Dynamic Content")
        if "image" in issue_text:
            focus_areas.append("Images/Media")
        if "navigation" in issue_text or "link" in issue_text:
            focus_areas.append("Navigation/Links")
        if "content" in issue_text or "text" in issue_text:
            focus_areas.append("Main Content")

        logger.info(
            f"Optimization strategy generated with {len(strategy.priority_actions)} "
            f"priority actions, focus areas: {focus_areas}"
        )

        return OptimizationResult(
            strategy=strategy,
            iteration=iteration,
            previous_score=previous_score,
            target_score=target_score,
            focus_areas=focus_areas,
        )

    def get_improved_prompt(
        self,
        original_url: str,
        quality: WebsiteCloneQuality,
        iteration: int,
    ) -> str:
        """
        Generate an improved task prompt for the scraper.

        This is a convenience method that returns just the improved prompt
        string, suitable for passing directly to the scraper agent.

        Args:
            original_url: The URL being scraped
            quality: Quality assessment from evaluator
            iteration: Current iteration number

        Returns:
            Improved task prompt string
        """
        result = self.optimize(
            url=original_url,
            issues=quality.issues,
            recommendations=quality.recommendations,
            previous_score=quality.overall_score,
            iteration=iteration,
        )
        return result.strategy.modified_task_prompt
