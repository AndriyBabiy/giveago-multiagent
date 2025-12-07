"""
Evaluator Agent using Pydantic AI for structured quality assessment.

This agent evaluates the quality of scraped website content using
structured output with Pydantic models. It assesses completeness,
asset coverage, and structural accuracy.
"""

from typing import Any, Dict, List, Optional
import logging

from pydantic import BaseModel, Field
from pydantic_ai import Agent

from src.agents.base import BaseAgent
from src.config import get_evaluator_llm_config
from src.cost_tracker import get_cost_tracker

logger = logging.getLogger(__name__)


# =============================================================================
# Pydantic Models for Structured Output
# =============================================================================

class WebsiteCloneQuality(BaseModel):
    """
    Structured quality assessment for a cloned website.

    This model is used by the Pydantic AI agent to produce validated,
    structured output from the evaluation.
    """

    completeness_score: float = Field(
        ge=0,
        le=1,
        description="Overall content completeness (0-1). 1.0 means all visible content captured.",
    )
    asset_coverage: float = Field(
        ge=0,
        le=1,
        description="CSS, JavaScript, and image asset coverage (0-1).",
    )
    structure_accuracy: float = Field(
        ge=0,
        le=1,
        description="HTML structure fidelity - how well the DOM structure is preserved (0-1).",
    )
    has_main_content: bool = Field(
        description="Whether the main content area was successfully captured.",
    )
    has_navigation: bool = Field(
        description="Whether navigation elements were captured.",
    )
    has_footer: bool = Field(
        description="Whether footer elements were captured.",
    )
    issues: List[str] = Field(
        default_factory=list,
        description="List of specific issues found during evaluation.",
    )
    recommendations: List[str] = Field(
        default_factory=list,
        description="List of recommendations for improving the clone quality.",
    )

    @property
    def overall_score(self) -> float:
        """Calculate overall quality score as weighted average."""
        return (
            self.completeness_score * 0.4 +
            self.asset_coverage * 0.3 +
            self.structure_accuracy * 0.3
        )

    @property
    def is_acceptable(self) -> bool:
        """Check if the quality meets minimum acceptable threshold."""
        return self.overall_score >= 0.7


class EvaluationResult(BaseModel):
    """Complete evaluation result including metadata."""

    quality: WebsiteCloneQuality
    evaluated_url: str = ""
    html_size_bytes: int = 0
    evaluation_notes: str = ""


# =============================================================================
# Evaluator Agent
# =============================================================================

class EvaluatorAgent(BaseAgent):
    """
    Quality evaluation agent using Pydantic AI.

    This agent:
    - Evaluates scraped content for completeness
    - Assesses asset coverage (CSS, JS, images)
    - Checks structural accuracy
    - Provides actionable recommendations

    Example:
        >>> evaluator = EvaluatorAgent()
        >>> result = evaluator.evaluate(html_content, url="https://example.com")
        >>> print(f"Quality score: {result.quality.overall_score}")
    """

    def __init__(
        self,
        name: str = "EvaluatorAgent",
    ):
        """
        Initialize the evaluator agent.

        Args:
            name: Agent name for logging
        """
        super().__init__(
            name=name,
            description="Evaluates website clone quality using structured AI assessment",
        )

        # Get LLM configuration
        llm_config = get_evaluator_llm_config()

        # Create Pydantic AI agent with structured output
        self._agent = Agent(
            llm_config.to_pydantic_ai_model_string(),
            output_type=WebsiteCloneQuality,
            instructions="""You are an expert web developer evaluating the quality of
            scraped website content. Analyze the HTML and provide detailed, accurate
            quality scores.

            When evaluating:
            - completeness_score: Check for main content, text, headings, images
            - asset_coverage: Look for CSS links, script tags, image sources
            - structure_accuracy: Verify proper HTML structure, semantic elements

            Be thorough but fair. Provide specific, actionable recommendations.""",
        )

    def process(self, task: str, context: Optional[Dict[str, Any]] = None) -> EvaluationResult:
        """
        Process an evaluation task.

        Args:
            task: HTML content to evaluate
            context: Optional context with URL and other metadata

        Returns:
            EvaluationResult with quality assessment
        """
        html = task
        url = ""
        if context:
            url = context.get("url", "")
            if "html" in context:
                html = context["html"]

        return self.evaluate(html, url)

    def evaluate(self, html: str, url: str = "") -> EvaluationResult:
        """
        Evaluate HTML content quality.

        Args:
            html: The HTML content to evaluate
            url: Optional URL for context

        Returns:
            EvaluationResult with structured quality assessment
        """
        logger.info(f"Evaluating content quality for {url or 'provided HTML'}")

        # Prepare evaluation prompt
        # Truncate HTML if too long (keep first 10k chars for evaluation)
        html_sample = html[:10000] if len(html) > 10000 else html
        extra_note = " (truncated for evaluation)" if len(html) > 10000 else ""

        evaluation_prompt = f"""
        Evaluate the following website HTML content{extra_note}:

        URL: {url or 'Not provided'}
        HTML Size: {len(html)} bytes

        ```html
        {html_sample}
        ```

        Provide a thorough quality assessment including:
        1. How complete is the content?
        2. Are CSS stylesheets, JavaScript, and images properly linked?
        3. Is the HTML structure semantically correct?
        4. What issues exist and how can they be fixed?
        """

        # Run evaluation
        result = self._agent.run_sync(evaluation_prompt)
        quality: WebsiteCloneQuality = result.output

        # Track token usage and cost
        tracker = get_cost_tracker()
        llm_config = get_evaluator_llm_config()
        try:
            # Note: result.usage() is a method that returns Usage object
            # with input_tokens and output_tokens attributes
            usage = result.usage()
            if usage:
                tracker.record_usage(
                    model=llm_config.model,
                    input_tokens=usage.input_tokens or 0,
                    output_tokens=usage.output_tokens or 0,
                    agent="EvaluatorAgent",
                )
        except Exception as e:
            logger.debug(f"Could not track evaluator token usage: {e}")

        logger.info(
            f"Evaluation complete: overall_score={quality.overall_score:.2f}, "
            f"issues={len(quality.issues)}"
        )

        return EvaluationResult(
            quality=quality,
            evaluated_url=url,
            html_size_bytes=len(html),
            evaluation_notes=f"Evaluated {len(html)} bytes of HTML content",
        )

    def quick_evaluate(self, html: str) -> float:
        """
        Perform a quick evaluation returning just the overall score.

        This is useful for conditional routing in workflows.

        Args:
            html: HTML content to evaluate

        Returns:
            Overall quality score (0-1)
        """
        result = self.evaluate(html)
        return result.quality.overall_score
