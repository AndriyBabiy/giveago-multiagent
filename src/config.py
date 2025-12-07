"""
Configuration module for the Multi-Agent Website Cloning System.

This module provides:
- Environment-based configuration using Pydantic Settings
- Universal LLM factory supporting multiple providers
- Browser configuration for stealth scraping
"""

from dataclasses import dataclass
from typing import Literal, Any
from functools import lru_cache
import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


# =============================================================================
# Pydantic Settings Configuration
# =============================================================================

class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    All settings can be overridden by setting the corresponding environment
    variable. See .env.example for documentation.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM Provider API Keys
    openai_api_key: str = Field(default="", description="OpenAI API key")
    anthropic_api_key: str = Field(default="", description="Anthropic API key")
    google_api_key: str = Field(default="", description="Google Gemini API key")
    groq_api_key: str = Field(default="", description="Groq API key")
    moonshot_api_key: str = Field(default="", description="Kimi/Moonshot API key")
    xai_api_key: str = Field(default="", description="xAI/Grok API key")
    zhipu_api_key: str = Field(default="", description="Zhipu AI/GLM API key")
    ollama_host: str = Field(default="127.0.0.1:11434", description="Ollama host")

    # Default Model Selection
    default_provider: Literal["openai", "anthropic", "google", "groq", "kimi", "xai", "zhipu", "ollama"] = Field(
        default="openai",
        description="Default LLM provider",
    )
    default_model: str = Field(default="gpt-5-mini", description="Default model name")

    # Evaluator Model (can be different from default)
    evaluator_provider: Literal["openai", "anthropic", "google", "groq", "kimi", "xai", "zhipu", "ollama"] = Field(
        default="anthropic",
        description="LLM provider for evaluator agent",
    )
    evaluator_model: str = Field(
        default="claude-sonnet-4-5",
        description="Model for evaluator agent",
    )

    # Browser Configuration
    browser_headless: bool = Field(default=False, description="Run browser in headless mode")
    browser_stealth: bool = Field(default=True, description="Enable stealth mode")
    browser_profile_dir: str = Field(
        default="~/.config/browseruse/profiles/default",
        description="Browser profile directory",
    )

    # Quality Thresholds
    min_quality_score: float = Field(default=0.9, ge=0.0, le=1.0)
    max_iterations: int = Field(default=5, ge=1, le=20)

    # Timeout Configuration
    llm_timeout: int = Field(default=120, ge=30, le=600, description="LLM call timeout in seconds")
    step_timeout: int = Field(default=180, ge=60, le=600, description="Agent step timeout in seconds")

    # Output Configuration
    output_dir: str = Field(default="./output", description="Output directory for cloned sites")
    serve_port: int = Field(default=8000, ge=1, le=65535, description="Port for local preview server")
    auto_open_browser: bool = Field(default=True, description="Auto-open browser when serving")

    # Logging
    log_level: str = Field(default="INFO")


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.

    This function is cached to avoid re-reading environment variables
    on every call. Clear the cache with get_settings.cache_clear() if
    you need to reload settings.
    """
    return Settings()


# =============================================================================
# LLM Configuration and Factory
# =============================================================================

@dataclass
class LLMConfig:
    """Configuration for an LLM instance."""

    provider: Literal["openai", "anthropic", "google", "groq", "kimi", "xai", "zhipu", "ollama"]
    model: str
    temperature: float = 0.0

    def to_pydantic_ai_model_string(self) -> str:
        """
        Convert to Pydantic AI model string format.

        Format: provider:model
        Examples: "openai:gpt-5-mini", "anthropic:claude-sonnet-4-5"

        Note: Kimi, xAI, and Zhipu use OpenAI-compatible APIs, so we use "openai" prefix
        but the base_url must be configured separately.
        """
        provider_map = {
            "openai": "openai",
            "anthropic": "anthropic",
            "google": "google-gla",
            "groq": "groq",
            "kimi": "openai",  # Kimi uses OpenAI-compatible API
            "xai": "openai",  # xAI uses OpenAI-compatible API
            "zhipu": "openai",  # Zhipu uses OpenAI-compatible API
            "ollama": "ollama",
        }
        return f"{provider_map[self.provider]}:{self.model}"


def get_langchain_llm(config: LLMConfig) -> Any:
    """
    Create a LangChain LLM instance for the specified provider.

    This factory function creates the appropriate LangChain chat model
    based on the provider configuration. It handles all the necessary
    imports and API key setup.

    Args:
        config: LLM configuration specifying provider, model, and temperature

    Returns:
        A LangChain BaseChatModel instance

    Raises:
        ValueError: If the provider is not supported
        ImportError: If the required LangChain provider package is not installed

    Example:
        >>> config = LLMConfig(provider="openai", model="gpt-4o")
        >>> llm = get_langchain_llm(config)
    """
    if config.provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=config.model, temperature=config.temperature)

    elif config.provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=config.model, temperature=config.temperature)

    elif config.provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=config.model, temperature=config.temperature)

    elif config.provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model=config.model, temperature=config.temperature)

    elif config.provider == "kimi":
        # Kimi/Moonshot uses OpenAI-compatible API
        from langchain_openai import ChatOpenAI
        settings = get_settings()
        return ChatOpenAI(
            model=config.model,
            temperature=config.temperature,
            api_key=settings.moonshot_api_key,
            base_url="https://api.moonshot.cn/v1",
        )

    elif config.provider == "xai":
        # xAI/Grok uses OpenAI-compatible API
        from langchain_openai import ChatOpenAI
        settings = get_settings()
        return ChatOpenAI(
            model=config.model,
            temperature=config.temperature,
            api_key=settings.xai_api_key,
            base_url="https://api.x.ai/v1",
        )

    elif config.provider == "zhipu":
        # Zhipu AI/GLM uses OpenAI-compatible API
        from langchain_openai import ChatOpenAI
        settings = get_settings()
        return ChatOpenAI(
            model=config.model,
            temperature=config.temperature,
            api_key=settings.zhipu_api_key,
            base_url="https://open.bigmodel.cn/api/paas/v4",
        )

    elif config.provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=config.model, temperature=config.temperature)

    else:
        raise ValueError(f"Unsupported provider: {config.provider}")


def get_browser_use_llm(config: LLMConfig) -> Any:
    """
    Create a browser-use compatible LLM instance.

    Browser-use provides its own chat classes that wrap LangChain models.
    This function creates the appropriate browser-use LLM.

    Args:
        config: LLM configuration

    Returns:
        A browser-use compatible LLM instance
    """
    from browser_use import ChatOpenAI, ChatAnthropic, ChatGoogle, ChatGroq

    if config.provider == "openai":
        return ChatOpenAI(model=config.model)

    elif config.provider == "anthropic":
        return ChatAnthropic(model=config.model)

    elif config.provider == "google":
        return ChatGoogle(model=config.model)

    elif config.provider == "groq":
        return ChatGroq(model=config.model)

    elif config.provider == "kimi":
        # Kimi/Moonshot uses OpenAI-compatible API
        settings = get_settings()
        return ChatOpenAI(
            model=config.model,
            api_key=settings.moonshot_api_key,
            base_url="https://api.moonshot.cn/v1",
        )

    elif config.provider == "xai":
        # xAI/Grok uses OpenAI-compatible API
        settings = get_settings()
        return ChatOpenAI(
            model=config.model,
            api_key=settings.xai_api_key,
            base_url="https://api.x.ai/v1",
        )

    elif config.provider == "zhipu":
        # Zhipu AI/GLM uses OpenAI-compatible API
        settings = get_settings()
        return ChatOpenAI(
            model=config.model,
            api_key=settings.zhipu_api_key,
            base_url="https://open.bigmodel.cn/api/paas/v4",
        )

    elif config.provider == "ollama":
        # Ollama uses OpenAI-compatible API
        return ChatOpenAI(
            model=config.model,
            api_key="none",
            base_url=f"http://{get_settings().ollama_host}/v1",
        )

    else:
        raise ValueError(f"Unsupported provider: {config.provider}")


# =============================================================================
# Browser Configuration
# =============================================================================

@dataclass
class BrowserConfig:
    """Configuration for the browser automation."""

    headless: bool = False
    stealth: bool = True
    channel: str = "chrome"
    user_data_dir: str = "~/.config/browseruse/profiles/default"
    viewport_width: int = 1920
    viewport_height: int = 1080
    wait_between_actions: float = 0.5
    highlight_elements: bool = True

    @classmethod
    def from_settings(cls) -> "BrowserConfig":
        """Create BrowserConfig from application settings."""
        settings = get_settings()
        return cls(
            headless=settings.browser_headless,
            stealth=settings.browser_stealth,
            user_data_dir=settings.browser_profile_dir,
        )

    def to_browser_kwargs(self) -> dict:
        """Convert to kwargs for browser-use Browser class."""
        # Note: 'stealth' is no longer a parameter in browser-use v0.10+
        # It now uses playwright-stealth automatically
        return {
            "headless": self.headless,
            "channel": self.channel,
            "user_data_dir": os.path.expanduser(self.user_data_dir),
            "viewport": {"width": self.viewport_width, "height": self.viewport_height},
            "wait_between_actions": self.wait_between_actions,
            "highlight_elements": self.highlight_elements,
        }


# =============================================================================
# Convenience Functions
# =============================================================================

def get_default_llm_config() -> LLMConfig:
    """Get the default LLM configuration from settings."""
    settings = get_settings()
    return LLMConfig(
        provider=settings.default_provider,
        model=settings.default_model,
    )


def get_evaluator_llm_config() -> LLMConfig:
    """Get the evaluator LLM configuration from settings."""
    settings = get_settings()
    return LLMConfig(
        provider=settings.evaluator_provider,
        model=settings.evaluator_model,
    )
