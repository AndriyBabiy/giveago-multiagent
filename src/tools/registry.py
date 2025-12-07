"""
Tool Registry for dynamic tool discovery and registration.

This module provides a decorator-based system for registering tools
that can be used by agents. It enables easy extensibility - just
decorate a function to make it available as a tool.

Example:
    @ToolRegistry.register("my_custom_tool")
    def my_tool(arg1: str, arg2: int) -> str:
        '''My custom tool description.'''
        return f"Processed {arg1} with {arg2}"

    # Later, retrieve the tool
    tool = ToolRegistry.get("my_custom_tool")
    result = tool("hello", 42)
"""

from typing import Any, Callable, Dict, List, Optional
import logging
import inspect

logger = logging.getLogger(__name__)


class ToolRegistry:
    """
    Central registry for tool management.

    This class provides a singleton-like registry where tools can be
    registered with decorators and retrieved by name. It supports
    metadata storage and tool discovery.

    Attributes:
        _tools: Dictionary mapping tool names to functions
        _metadata: Dictionary mapping tool names to their metadata

    Example:
        >>> @ToolRegistry.register("greet")
        ... def greet(name: str) -> str:
        ...     '''Greet a person.'''
        ...     return f"Hello, {name}!"
        >>>
        >>> greet_tool = ToolRegistry.get("greet")
        >>> greet_tool("World")
        'Hello, World!'
    """

    _tools: Dict[str, Callable] = {}
    _metadata: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def register(
        cls,
        name: str,
        description: str = None,
        category: str = "general",
        **kwargs,
    ) -> Callable:
        """
        Decorator to register a tool function.

        Args:
            name: Unique name for the tool
            description: Optional description (uses docstring if not provided)
            category: Category for grouping tools
            **kwargs: Additional metadata to store

        Returns:
            Decorator function

        Example:
            @ToolRegistry.register("fetch_url", category="web")
            def fetch_url(url: str) -> str:
                '''Fetch content from a URL.'''
                pass
        """

        def decorator(func: Callable) -> Callable:
            # Store the function
            cls._tools[name] = func

            # Build metadata
            doc = description or func.__doc__ or ""
            sig = inspect.signature(func)

            cls._metadata[name] = {
                "name": name,
                "description": doc.strip(),
                "category": category,
                "parameters": {
                    param.name: {
                        "type": param.annotation.__name__
                        if param.annotation != inspect.Parameter.empty
                        else "Any",
                        "default": param.default
                        if param.default != inspect.Parameter.empty
                        else None,
                    }
                    for param in sig.parameters.values()
                },
                "return_type": sig.return_annotation.__name__
                if sig.return_annotation != inspect.Signature.empty
                else "Any",
                **kwargs,
            }

            logger.debug(f"Registered tool: {name}")
            return func

        return decorator

    @classmethod
    def get(cls, name: str) -> Optional[Callable]:
        """
        Get a registered tool by name.

        Args:
            name: The tool name

        Returns:
            The tool function or None if not found
        """
        return cls._tools.get(name)

    @classmethod
    def get_metadata(cls, name: str) -> Optional[Dict[str, Any]]:
        """
        Get metadata for a registered tool.

        Args:
            name: The tool name

        Returns:
            Dictionary with tool metadata or None
        """
        return cls._metadata.get(name)

    @classmethod
    def list_tools(cls, category: str = None) -> List[str]:
        """
        List all registered tool names.

        Args:
            category: Optional category filter

        Returns:
            List of tool names
        """
        if category:
            return [
                name
                for name, meta in cls._metadata.items()
                if meta.get("category") == category
            ]
        return list(cls._tools.keys())

    @classmethod
    def list_categories(cls) -> List[str]:
        """
        List all tool categories.

        Returns:
            List of unique category names
        """
        return list(set(meta.get("category", "general") for meta in cls._metadata.values()))

    @classmethod
    def get_all_metadata(cls) -> Dict[str, Dict[str, Any]]:
        """
        Get metadata for all registered tools.

        Returns:
            Dictionary mapping tool names to their metadata
        """
        return cls._metadata.copy()

    @classmethod
    def clear(cls) -> None:
        """
        Clear all registered tools.

        Warning: This removes all tools from the registry.
        Use with caution, mainly for testing.
        """
        cls._tools.clear()
        cls._metadata.clear()
        logger.debug("Tool registry cleared")

    @classmethod
    def unregister(cls, name: str) -> bool:
        """
        Remove a tool from the registry.

        Args:
            name: The tool name to remove

        Returns:
            True if tool was removed, False if not found
        """
        if name in cls._tools:
            del cls._tools[name]
            del cls._metadata[name]
            logger.debug(f"Unregistered tool: {name}")
            return True
        return False
