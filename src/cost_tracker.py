"""
Cost Tracking Module for Multi-Agent Website Cloning System.

Tracks LLM token usage and calculates costs based on model pricing.
Provides a singleton tracker for cumulative cost tracking across the session.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional
import threading


# =============================================================================
# Model Pricing Data (December 2025 - per 1M tokens)
# =============================================================================

# Format: model_name -> (input_cost_per_1M, output_cost_per_1M)
MODEL_PRICING: Dict[str, tuple[float, float]] = {
    # OpenAI
    "gpt-5": (1.25, 10.0),
    "gpt-5.1": (1.25, 10.0),
    "gpt-5-mini": (0.25, 2.0),
    "gpt-5-nano": (0.05, 0.40),
    "o3": (10.0, 40.0),
    "o4-mini": (1.10, 4.40),
    "o3-pro": (15.0, 60.0),
    "gpt-4o": (5.0, 20.0),
    "gpt-4o-mini": (0.15, 0.60),

    # Anthropic
    "claude-opus-4-5": (5.0, 25.0),
    "claude-opus-4-5-20251101": (5.0, 25.0),
    "claude-sonnet-4-5": (3.0, 15.0),
    "claude-sonnet-4-5-20250929": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
    "claude-sonnet-4-0": (3.0, 15.0),
    "claude-3-5-sonnet-20241022": (3.0, 15.0),

    # Google Gemini
    "gemini-3-pro-preview": (2.0, 12.0),
    "gemini-2.5-pro": (1.25, 10.0),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-flash-lite": (0.10, 0.40),

    # Groq
    "llama-4-scout": (0.11, 0.34),
    "llama-4-maverick": (0.20, 0.60),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "qwen3-32b": (0.29, 0.59),
    "kimi-k2-0905": (1.0, 3.0),
    "gpt-oss-120b": (0.15, 0.60),
    "gpt-oss-20b": (0.075, 0.30),

    # Kimi / Moonshot
    "kimi-k2": (0.60, 2.50),
    "kimi-k2-turbo": (1.15, 8.0),
    "kimi-latest": (0.50, 2.50),  # average estimate
    "moonshot-v1-8k": (0.20, 2.0),
    "moonshot-v1-32k": (1.0, 3.0),
    "moonshot-v1-128k": (2.0, 5.0),

    # xAI / Grok
    "grok-4.1": (5.0, 25.0),  # estimate based on capability
    "grok-4.1-fast": (3.0, 15.0),
    "grok-3": (3.0, 15.0),
    "grok-3-fast": (5.0, 25.0),
    "grok-3-mini": (0.30, 0.50),
    "grok-3-mini-fast": (0.60, 4.0),

    # Zhipu AI / GLM
    "glm-4.6": (0.60, 2.20),
    "glm-4.5": (0.60, 2.20),
    "glm-4.5v": (0.60, 1.80),
    "glm-4.5-x": (2.20, 8.90),
    "glm-4.5-airx": (1.10, 4.50),
    "glm-4.5-air": (0.20, 1.10),
    "glm-4-32b": (0.10, 0.10),
    "glm-4.5-flash": (0.0, 0.0),  # Free tier
}

# Default pricing for unknown models (conservative estimate)
DEFAULT_PRICING = (1.0, 5.0)


# =============================================================================
# Cost Tracker
# =============================================================================

@dataclass
class UsageRecord:
    """Record of a single LLM call."""
    model: str
    input_tokens: int
    output_tokens: int
    cost: float
    agent: str = ""


@dataclass
class CostTracker:
    """
    Tracks cumulative LLM costs across the session.

    Thread-safe singleton for tracking all LLM usage.
    """

    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost: float = 0.0
    records: list = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def get_pricing(self, model: str) -> tuple[float, float]:
        """Get pricing for a model (input, output per 1M tokens)."""
        # Try exact match first
        if model in MODEL_PRICING:
            return MODEL_PRICING[model]

        # Try partial match (for versioned model names)
        for known_model, pricing in MODEL_PRICING.items():
            if known_model in model or model in known_model:
                return pricing

        return DEFAULT_PRICING

    def calculate_cost(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
    ) -> float:
        """Calculate cost for a given usage."""
        input_price, output_price = self.get_pricing(model)

        input_cost = (input_tokens / 1_000_000) * input_price
        output_cost = (output_tokens / 1_000_000) * output_price

        return input_cost + output_cost

    def record_usage(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        agent: str = "",
    ) -> float:
        """
        Record LLM usage and return the cost.

        Args:
            model: Model name used
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            agent: Name of the agent that made the call

        Returns:
            Cost in USD for this usage
        """
        cost = self.calculate_cost(model, input_tokens, output_tokens)

        with self._lock:
            self.total_input_tokens += input_tokens
            self.total_output_tokens += output_tokens
            self.total_cost += cost

            self.records.append(UsageRecord(
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost=cost,
                agent=agent,
            ))

        return cost

    def estimate_tokens(self, text: str) -> int:
        """
        Rough estimate of tokens in text.

        Uses the approximation of ~4 characters per token.
        For accurate counts, use tiktoken or the model's tokenizer.
        """
        return len(text) // 4

    def get_summary(self) -> dict:
        """Get summary of all usage."""
        with self._lock:
            return {
                "total_input_tokens": self.total_input_tokens,
                "total_output_tokens": self.total_output_tokens,
                "total_tokens": self.total_input_tokens + self.total_output_tokens,
                "total_cost_usd": self.total_cost,
                "num_calls": len(self.records),
            }

    def format_summary(self) -> str:
        """Format a human-readable cost summary."""
        summary = self.get_summary()

        lines = [
            "Cost Summary",
            "-" * 40,
            f"Total Tokens:  {summary['total_tokens']:,}",
            f"  Input:       {summary['total_input_tokens']:,}",
            f"  Output:      {summary['total_output_tokens']:,}",
            f"API Calls:     {summary['num_calls']}",
            f"Total Cost:    ${summary['total_cost_usd']:.4f}",
        ]

        return "\n".join(lines)

    def format_compact(self) -> str:
        """Format a compact one-line summary."""
        summary = self.get_summary()
        return (
            f"Cost: ${summary['total_cost_usd']:.4f} | "
            f"Tokens: {summary['total_tokens']:,} | "
            f"Calls: {summary['num_calls']}"
        )

    def reset(self):
        """Reset all tracking data."""
        with self._lock:
            self.total_input_tokens = 0
            self.total_output_tokens = 0
            self.total_cost = 0.0
            self.records.clear()


# =============================================================================
# Singleton Instance
# =============================================================================

_tracker: Optional[CostTracker] = None
_tracker_lock = threading.Lock()


def get_cost_tracker() -> CostTracker:
    """Get the global cost tracker instance."""
    global _tracker

    if _tracker is None:
        with _tracker_lock:
            if _tracker is None:
                _tracker = CostTracker()

    return _tracker


def reset_cost_tracker():
    """Reset the global cost tracker."""
    global _tracker

    with _tracker_lock:
        _tracker = CostTracker()
