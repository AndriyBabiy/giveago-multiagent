"""
Main Entry Point for the Multi-Agent Website Cloning System.

This module provides the CLI interface for running the website cloner.
It handles argument parsing, configuration loading, and workflow execution.

Usage:
    python -m src.main --url https://example.com
    python -m src.main --url https://example.com --output clone.html
    python -m src.main --url https://example.com --serve
"""

import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.logging import RichHandler
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel
from rich.table import Table

from src.config import get_settings
from src.graphs.cloning_workflow import clone_website
from src.cost_tracker import get_cost_tracker, reset_cost_tracker
from src.server import LocalServer
from src.utils.ssl_fix import setup_ssl_certificates


# Initialize Rich console for pretty output
console = Console()


def setup_logging(level: str = "INFO") -> None:
    """
    Configure logging with Rich handler for pretty console output.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
    """
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )


def parse_args() -> argparse.Namespace:
    """
    Parse command line arguments.

    Returns:
        Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        description="Multi-Agent Website Cloning System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Clone a website
    python -m src.main --url https://example.com

    # Clone and save to file
    python -m src.main --url https://example.com --output clone.html

    # Clone with assets and serve locally
    python -m src.main --url https://example.com --serve

    # Clone to custom directory and serve on custom port
    python -m src.main --url https://example.com --serve --output-dir ./my-clone --port 3000

    # Enable debug logging
    python -m src.main --url https://example.com --debug

    # Set custom quality threshold
    python -m src.main --url https://example.com --quality 0.95
        """,
    )

    parser.add_argument(
        "--url", "-u",
        type=str,
        required=True,
        help="URL of the website to clone",
    )

    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output file path for cloned HTML (default: print to console)",
    )

    parser.add_argument(
        "--output-dir", "-O",
        type=str,
        default=None,
        help="Output directory for complete clone with assets (default: ./output/{domain})",
    )

    parser.add_argument(
        "--serve", "-s",
        action="store_true",
        help="Start local server to preview the cloned site",
    )

    parser.add_argument(
        "--port", "-p",
        type=int,
        default=None,
        help="Port for local preview server (default: 8000)",
    )

    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Don't auto-open browser when serving",
    )

    parser.add_argument(
        "--quality", "-q",
        type=float,
        default=None,
        help="Minimum quality score threshold (0.0-1.0, default from settings)",
    )

    parser.add_argument(
        "--max-iterations", "-i",
        type=int,
        default=None,
        help="Maximum optimization iterations (default from settings)",
    )

    parser.add_argument(
        "--debug", "-d",
        action="store_true",
        help="Enable debug logging",
    )

    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Show browser window during scraping",
    )

    parser.add_argument(
        "--version", "-v",
        action="version",
        version="website-cloner 0.1.0",
    )

    return parser.parse_args()


def display_result_summary(result: dict) -> None:
    """
    Display a summary of the cloning result using Rich tables.

    Args:
        result: The workflow result dictionary
    """
    # Create summary table
    table = Table(title="Cloning Result Summary", show_header=False)
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Target URL", result.get("target_url", "N/A"))
    table.add_row("Quality Score", f"{result.get('quality_score', 0):.2%}")
    table.add_row("Iterations", str(result.get("iteration", 0)))
    table.add_row("HTML Size", f"{len(result.get('scraped_html', '')):#,} bytes")
    table.add_row("Pages Visited", str(len(result.get("urls_visited", []))))
    table.add_row("Stylesheets", str(len(result.get("stylesheets", []))))
    table.add_row("Scripts", str(len(result.get("scripts", []))))
    table.add_row("Images", str(len(result.get("images", []))))

    # Show output path if assets were saved
    if result.get("output_path"):
        table.add_row("", "")  # Separator
        table.add_row("[bold]Output Path[/bold]", f"[bold]{result['output_path']}[/bold]")
        asset_count = len(result.get("asset_mappings", {}))
        table.add_row("  Assets Downloaded", str(asset_count))

    # Add cost tracking info
    tracker = get_cost_tracker()
    summary = tracker.get_summary()
    table.add_row("", "")  # Separator
    table.add_row("[bold]Estimated Cost[/bold]", f"[bold]${summary['total_cost_usd']:.4f}[/bold]")
    table.add_row("  Total Tokens", f"{summary['total_tokens']:,}")
    table.add_row("  Input Tokens", f"{summary['total_input_tokens']:,}")
    table.add_row("  Output Tokens", f"{summary['total_output_tokens']:,}")
    table.add_row("  API Calls", str(summary['num_calls']))

    console.print(table)

    # Show errors if any
    errors = result.get("errors", [])
    if errors:
        console.print("\n[yellow]Warnings/Errors:[/yellow]")
        for error in errors:
            console.print(f"  [red]- {error}[/red]")

    # Show quality details
    quality = result.get("quality", {})
    if quality:
        console.print("\n[cyan]Quality Assessment:[/cyan]")
        if quality.get("issues"):
            console.print("  [yellow]Issues:[/yellow]")
            for issue in quality["issues"]:
                console.print(f"    - {issue}")
        if quality.get("recommendations"):
            console.print("  [green]Recommendations:[/green]")
            for rec in quality["recommendations"]:
                console.print(f"    - {rec}")


async def main_async(args: argparse.Namespace) -> int:
    """
    Main async entry point.

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    # Reset cost tracker for this session
    reset_cost_tracker()

    # Determine if we should save assets (required for serving)
    save_assets = args.serve or args.output_dir is not None

    # Display header
    console.print(Panel.fit(
        "[bold cyan]Multi-Agent Website Cloning System[/bold cyan]\n"
        "[dim]Using browser-use + LangGraph + Pydantic AI[/dim]",
        border_style="cyan",
    ))

    console.print(f"\n[bold]Target URL:[/bold] {args.url}")
    if save_assets:
        console.print(f"[bold]Mode:[/bold] Complete clone with assets")
    if args.serve:
        settings = get_settings()
        port = args.port or settings.serve_port
        console.print(f"[bold]Server:[/bold] Will start on port {port}")
    console.print()

    # Run the cloning workflow with progress indicator
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Cloning website...", total=None)

        try:
            result = await clone_website(
                url=args.url,
                thread_id=f"cli-{args.url}",
                save_assets=save_assets,
                output_dir=args.output_dir,
            )
        except Exception as e:
            progress.stop()
            console.print(f"\n[red]Error:[/red] {e}")
            return 1

    # Display results
    console.print("\n")
    display_result_summary(result)

    # Save output if requested (simple HTML file)
    if args.output and not save_assets:
        output_path = Path(args.output)
        html = result.get("scraped_html", "")

        if html:
            output_path.write_text(html, encoding="utf-8")
            console.print(f"\n[green]Saved to:[/green] {output_path}")
        else:
            console.print("\n[yellow]Warning:[/yellow] No HTML content to save")

    # Start local server if requested
    server: Optional[LocalServer] = None
    if args.serve and result.get("output_path"):
        settings = get_settings()
        port = args.port or settings.serve_port
        open_browser = not args.no_browser and settings.auto_open_browser

        server = LocalServer(
            directory=result["output_path"],
            port=port,
        )

        try:
            server.start_background(open_browser=open_browser)

            console.print(f"\n[green]Server started at:[/green] {server.get_url()}")
            console.print(f"[dim]Serving files from: {result['output_path']}[/dim]")
            console.print("\n[yellow]Press Ctrl+C to stop the server[/yellow]")

            # Wait for interrupt
            try:
                server.wait()
            except KeyboardInterrupt:
                pass

        finally:
            if server and server.is_running():
                server.stop()
                console.print("\n[dim]Server stopped[/dim]")

    # Return appropriate exit code
    quality_score = result.get("quality_score", 0)
    settings = get_settings()
    threshold = args.quality or settings.min_quality_score

    if quality_score >= threshold:
        console.print(f"\n[green]Success![/green] Quality score {quality_score:.2%} >= {threshold:.2%}")
        return 0
    else:
        console.print(f"\n[yellow]Warning:[/yellow] Quality score {quality_score:.2%} < {threshold:.2%}")
        return 1


def main() -> None:
    """
    Main entry point for the CLI.
    """
    args = parse_args()

    # Setup SSL certificates (fixes macOS issues)
    setup_ssl_certificates()

    # Setup logging
    log_level = "DEBUG" if args.debug else get_settings().log_level
    setup_logging(log_level)

    # Run async main
    try:
        exit_code = asyncio.run(main_async(args))
        sys.exit(exit_code)
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(130)
    except Exception as e:
        console.print(f"\n[red]Fatal error:[/red] {e}")
        if args.debug:
            console.print_exception()
        sys.exit(1)


if __name__ == "__main__":
    main()
