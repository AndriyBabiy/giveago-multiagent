"""
Agent modules for the Multi-Agent Website Cloning System.

This package contains:
- BaseAgent: Abstract base class for all agents
- ScraperAgent: Browser-use based web scraper
- EvaluatorAgent: Quality evaluation using Pydantic AI
- OptimizerAgent: Feedback and improvement suggestions
"""

from src.agents.base import BaseAgent
from src.agents.scraper import ScraperAgent
from src.agents.evaluator import EvaluatorAgent, WebsiteCloneQuality
from src.agents.optimizer import OptimizerAgent

__all__ = [
    "BaseAgent",
    "ScraperAgent",
    "EvaluatorAgent",
    "OptimizerAgent",
    "WebsiteCloneQuality",
]
