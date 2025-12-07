"""
Base Agent Abstract Class

This module provides the abstract base class that all agents in the system
must inherit from. It defines the common interface and provides hooks for
validation and lifecycle management.

Example:
    class MyCustomAgent(BaseAgent):
        def process(self, task: str, context: dict = None) -> dict:
            # Your implementation here
            return {"result": "processed"}
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
import logging

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """
    Abstract base class for all agents in the website cloning system.

    This class defines the common interface that all agents must implement.
    It provides:
    - A standard process() method for task execution
    - A run() method that handles validation and error handling
    - Logging and lifecycle hooks

    Attributes:
        name: Human-readable name for the agent
        description: Description of what the agent does

    Example:
        >>> class MyAgent(BaseAgent):
        ...     def process(self, task: str, context: dict = None) -> dict:
        ...         return {"result": task.upper()}
        >>>
        >>> agent = MyAgent(name="MyAgent")
        >>> result = agent.run("hello")
        >>> print(result)  # {"result": "HELLO"}
    """

    def __init__(
        self,
        name: str = "BaseAgent",
        description: str = "",
    ):
        """
        Initialize the base agent.

        Args:
            name: Human-readable name for this agent instance
            description: Optional description of the agent's purpose
        """
        self.name = name
        self.description = description
        self._logger = logging.getLogger(f"{__name__}.{name}")

    @abstractmethod
    def process(self, task: str, context: Optional[Dict[str, Any]] = None) -> Any:
        """
        Process a task and return the result.

        This is the main method that subclasses must implement. It receives
        a task description and optional context, and returns the processing
        result.

        Args:
            task: The task description or instruction
            context: Optional dictionary with additional context

        Returns:
            The processing result (type depends on the specific agent)

        Raises:
            NotImplementedError: If not overridden in subclass
        """
        pass

    def validate(self, task: str) -> bool:
        """
        Validate the task before processing.

        Override this method to add custom validation logic. The default
        implementation just checks that the task is non-empty.

        Args:
            task: The task to validate

        Returns:
            True if the task is valid, False otherwise

        Raises:
            ValueError: If the task is invalid
        """
        if not task or not task.strip():
            raise ValueError("Task cannot be empty")
        return True

    def pre_process(self, task: str, context: Optional[Dict[str, Any]] = None) -> None:
        """
        Hook called before processing.

        Override this method to add setup logic that should run before
        the main process() method.

        Args:
            task: The task about to be processed
            context: Optional context dictionary
        """
        self._logger.debug(f"Starting task: {task[:50]}...")

    def post_process(self, result: Any) -> Any:
        """
        Hook called after processing.

        Override this method to add cleanup logic or result transformation
        that should run after the main process() method.

        Args:
            result: The result from process()

        Returns:
            The (potentially modified) result
        """
        self._logger.debug(f"Task completed with result type: {type(result).__name__}")
        return result

    def run(self, task: str, **kwargs) -> Any:
        """
        Execute the agent on a task with full lifecycle management.

        This method:
        1. Validates the task
        2. Calls pre_process hook
        3. Executes process()
        4. Calls post_process hook
        5. Returns the result

        Args:
            task: The task to execute
            **kwargs: Additional arguments passed to process() as context

        Returns:
            The processing result after post_process

        Raises:
            ValueError: If task validation fails
            Exception: Any exception raised by process()
        """
        self.validate(task)

        context = kwargs if kwargs else None
        self.pre_process(task, context)

        try:
            result = self.process(task, context)
        except Exception as e:
            self._logger.error(f"Error processing task: {e}")
            raise

        return self.post_process(result)

    async def arun(self, task: str, **kwargs) -> Any:
        """
        Async version of run() for async agents.

        Override this in subclasses that have async process methods.
        The default implementation just calls run().

        Args:
            task: The task to execute
            **kwargs: Additional arguments passed to process() as context

        Returns:
            The processing result
        """
        return self.run(task, **kwargs)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name='{self.name}')"
