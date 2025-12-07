"""
Local Development Server for previewing cloned websites.

Provides a simple HTTP server to view the cloned website locally.
"""

import logging
import os
import socket
import threading
import webbrowser
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from typing import Optional

logger = logging.getLogger(__name__)


class QuietHTTPRequestHandler(SimpleHTTPRequestHandler):
    """HTTP request handler that suppresses access logs."""

    def log_message(self, format, *args):
        """Suppress default access logging."""
        pass

    def log_error(self, format, *args):
        """Log errors to our logger instead."""
        logger.warning(format % args)


class CORSHTTPRequestHandler(QuietHTTPRequestHandler):
    """HTTP request handler with CORS headers for local development."""

    def end_headers(self):
        """Add CORS headers to all responses."""
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', '*')
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        super().end_headers()

    def do_OPTIONS(self):
        """Handle CORS preflight requests."""
        self.send_response(200)
        self.end_headers()


class LocalServer:
    """
    Simple HTTP server for previewing cloned websites.

    Features:
    - Serves static files from a directory
    - CORS headers enabled for local development
    - Auto-open browser option
    - Runs in background thread
    - Graceful shutdown

    Example:
        >>> server = LocalServer("./output/example.com", port=8000)
        >>> server.start_background(open_browser=True)
        >>> # Server is now running at http://localhost:8000
        >>> server.stop()
    """

    def __init__(
        self,
        directory: str,
        port: int = 8000,
        host: str = "localhost",
    ):
        """
        Initialize the local server.

        Args:
            directory: Directory to serve files from
            port: Port to listen on
            host: Host to bind to
        """
        self.directory = os.path.abspath(directory)
        self.port = port
        self.host = host

        self._server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False

    def get_url(self) -> str:
        """Get the server URL."""
        return f"http://{self.host}:{self.port}"

    def _find_available_port(self, start_port: int, max_attempts: int = 100) -> int:
        """Find an available port starting from start_port."""
        for port in range(start_port, start_port + max_attempts):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind((self.host, port))
                    return port
            except OSError:
                continue

        raise RuntimeError(f"Could not find available port in range {start_port}-{start_port + max_attempts}")

    def start(self, open_browser: bool = False) -> None:
        """
        Start the server (blocking).

        Args:
            open_browser: Whether to open the browser automatically
        """
        if not os.path.exists(self.directory):
            raise FileNotFoundError(f"Directory not found: {self.directory}")

        # Find available port
        try:
            self.port = self._find_available_port(self.port)
        except RuntimeError:
            logger.warning(f"Port {self.port} in use, trying to find alternative...")
            self.port = self._find_available_port(self.port + 1)

        # Create handler with directory
        handler = partial(CORSHTTPRequestHandler, directory=self.directory)

        try:
            self._server = HTTPServer((self.host, self.port), handler)
            self._running = True

            logger.info(f"Starting server at {self.get_url()}")
            logger.info(f"Serving files from {self.directory}")

            if open_browser:
                webbrowser.open(self.get_url())

            self._server.serve_forever()

        except KeyboardInterrupt:
            logger.info("Server stopped by user")
        finally:
            self.stop()

    def start_background(self, open_browser: bool = False) -> None:
        """
        Start the server in a background thread.

        Args:
            open_browser: Whether to open the browser automatically
        """
        if self._running:
            logger.warning("Server is already running")
            return

        if not os.path.exists(self.directory):
            raise FileNotFoundError(f"Directory not found: {self.directory}")

        # Find available port
        try:
            self.port = self._find_available_port(self.port)
        except RuntimeError:
            self.port = self._find_available_port(self.port + 1)

        # Create handler with directory
        handler = partial(CORSHTTPRequestHandler, directory=self.directory)

        self._server = HTTPServer((self.host, self.port), handler)
        self._running = True

        def serve():
            try:
                self._server.serve_forever()
            except Exception as e:
                logger.error(f"Server error: {e}")
            finally:
                self._running = False

        self._thread = threading.Thread(target=serve, daemon=True)
        self._thread.start()

        logger.info(f"Server started at {self.get_url()}")
        logger.info(f"Serving files from {self.directory}")

        if open_browser:
            webbrowser.open(self.get_url())

    def stop(self) -> None:
        """Stop the server."""
        if self._server:
            self._server.shutdown()
            self._server = None

        self._running = False

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
            self._thread = None

        logger.info("Server stopped")

    def is_running(self) -> bool:
        """Check if the server is running."""
        return self._running

    def wait(self) -> None:
        """Wait for the server to stop (for background mode)."""
        if self._thread:
            try:
                self._thread.join()
            except KeyboardInterrupt:
                self.stop()


def serve_directory(
    directory: str,
    port: int = 8000,
    open_browser: bool = True,
    blocking: bool = True,
) -> Optional[LocalServer]:
    """
    Convenience function to serve a directory.

    Args:
        directory: Directory to serve
        port: Port to listen on
        open_browser: Whether to open browser
        blocking: Whether to block or run in background

    Returns:
        LocalServer instance if non-blocking, None if blocking
    """
    server = LocalServer(directory, port=port)

    if blocking:
        server.start(open_browser=open_browser)
        return None
    else:
        server.start_background(open_browser=open_browser)
        return server
