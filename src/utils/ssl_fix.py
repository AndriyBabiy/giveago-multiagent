"""
SSL Certificate Fix for macOS Python.

This module provides utilities to fix SSL certificate verification issues
that commonly occur on macOS when Python is installed without proper
certificate configuration.

The main issue is that Python on macOS doesn't use the system certificate
store by default. This module configures Python to use certifi's certificate
bundle, which includes trusted root certificates.

Usage:
    # At the start of your application
    from src.utils.ssl_fix import setup_ssl_certificates
    setup_ssl_certificates()

    # Or get an SSL context for aiohttp/requests
    from src.utils.ssl_fix import get_ssl_context
    ssl_context = get_ssl_context()
"""

import os
import ssl
import sys
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def get_certifi_path() -> Optional[str]:
    """
    Get the path to certifi's CA bundle.

    Returns:
        Path to certifi's cacert.pem file, or None if certifi is not installed.
    """
    try:
        import certifi
        return certifi.where()
    except ImportError:
        logger.warning(
            "certifi package not installed. SSL certificate verification may fail. "
            "Install with: pip install certifi"
        )
        return None


def setup_ssl_certificates() -> bool:
    """
    Configure Python's SSL module to use certifi's certificate bundle.

    This sets environment variables that are used by various HTTP libraries:
    - SSL_CERT_FILE: Used by Python's ssl module
    - REQUESTS_CA_BUNDLE: Used by the requests library
    - CURL_CA_BUNDLE: Used by curl-based libraries

    Returns:
        True if certificates were configured successfully, False otherwise.

    Example:
        >>> from src.utils.ssl_fix import setup_ssl_certificates
        >>> setup_ssl_certificates()
        True
    """
    cert_path = get_certifi_path()

    if cert_path is None:
        return False

    if not os.path.exists(cert_path):
        logger.error(f"Certificate file not found: {cert_path}")
        return False

    # Set environment variables for various libraries
    os.environ['SSL_CERT_FILE'] = cert_path
    os.environ['REQUESTS_CA_BUNDLE'] = cert_path
    os.environ['CURL_CA_BUNDLE'] = cert_path

    logger.debug(f"SSL certificates configured: {cert_path}")
    return True


def get_ssl_context(verify: bool = True) -> ssl.SSLContext:
    """
    Create an SSL context with proper certificate verification.

    This creates an SSL context that uses certifi's certificate bundle,
    fixing common SSL errors on macOS.

    Args:
        verify: Whether to verify SSL certificates. Set to False only for
                debugging - this is insecure for production use.

    Returns:
        Configured SSLContext object.

    Example:
        >>> import aiohttp
        >>> from src.utils.ssl_fix import get_ssl_context
        >>> ssl_context = get_ssl_context()
        >>> connector = aiohttp.TCPConnector(ssl=ssl_context)
        >>> async with aiohttp.ClientSession(connector=connector) as session:
        ...     async with session.get('https://example.com') as response:
        ...         print(response.status)
    """
    if not verify:
        # Create unverified context (insecure!)
        logger.warning("Creating SSL context without verification - INSECURE!")
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        return context

    # Create verified context with certifi certificates
    cert_path = get_certifi_path()

    if cert_path:
        context = ssl.create_default_context(cafile=cert_path)
    else:
        # Fall back to system default (may fail on macOS)
        context = ssl.create_default_context()

    return context


def diagnose_ssl() -> dict:
    """
    Diagnose SSL configuration issues.

    Returns a dictionary with diagnostic information about the SSL setup.

    Returns:
        Dictionary containing:
        - python_version: Python version string
        - ssl_version: OpenSSL version string
        - certifi_installed: Whether certifi is installed
        - certifi_path: Path to certifi's cacert.pem (if installed)
        - cert_file_exists: Whether the cert file exists
        - env_ssl_cert_file: Value of SSL_CERT_FILE env var
        - env_requests_ca: Value of REQUESTS_CA_BUNDLE env var
        - platform: Platform string (e.g., 'darwin' for macOS)
        - recommendation: Suggested fix if issues found
    """
    result = {
        "python_version": sys.version,
        "ssl_version": ssl.OPENSSL_VERSION,
        "platform": sys.platform,
        "certifi_installed": False,
        "certifi_path": None,
        "cert_file_exists": False,
        "env_ssl_cert_file": os.environ.get("SSL_CERT_FILE", ""),
        "env_requests_ca": os.environ.get("REQUESTS_CA_BUNDLE", ""),
        "recommendation": None,
    }

    try:
        import certifi
        result["certifi_installed"] = True
        result["certifi_path"] = certifi.where()
        result["cert_file_exists"] = os.path.exists(result["certifi_path"])
    except ImportError:
        pass

    # Generate recommendation
    if not result["certifi_installed"]:
        result["recommendation"] = "Install certifi: pip install certifi"
    elif not result["cert_file_exists"]:
        result["recommendation"] = f"Certificate file missing: {result['certifi_path']}"
    elif not result["env_ssl_cert_file"]:
        result["recommendation"] = "Run setup_ssl_certificates() at application startup"
    else:
        result["recommendation"] = "SSL configuration looks correct"

    return result


# Auto-configure SSL when module is imported (optional)
# Uncomment the following line to enable automatic setup:
# setup_ssl_certificates()
