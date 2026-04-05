"""
checkinnit CLI - Main Command Router

Provides the main entry point and argument parsing for all checkinnit commands.
"""

import argparse
import sys
from pathlib import Path

from . import __version__


def main():
    """Main entry point for checkinnit CLI."""
    parser = argparse.ArgumentParser(
        prog="checkinnit",
        description="Git-native AI code intelligence layer",
        epilog="Run 'checkinnit <command> --help' for command-specific help.",
    )

    parser.add_argument(
        "--version", "-v",
        action="version",
        version=f"checkinnit {__version__}",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        title="commands",
        description="Available commands",
    )

    # init command
    init_parser = subparsers.add_parser(
        "init",
        help="Initialize .checkinnit/ in current Git repository",
        description="Creates the .checkinnit/ directory structure and configures the AI code intelligence layer.",
    )
    init_parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Reinitialize even if .checkinnit/ already exists",
    )
    init_parser.add_argument(
        "--no-hook",
        action="store_true",
        help="Skip installing the post-commit Git hook",
    )

    # analyze command
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Analyze a commit for risks and issues",
        description="Runs AI analysis on the specified commit (defaults to HEAD).",
    )
    analyze_parser.add_argument(
        "commit_sha",
        nargs="?",
        default="HEAD",
        help="Commit SHA to analyze (default: HEAD)",
    )
    analyze_parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Re-analyze even if commit was already analyzed",
    )
    analyze_parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Suppress detailed output",
    )
    analyze_parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON",
    )

    # status command
    status_parser = subparsers.add_parser(
        "status",
        help="Show current checkinnit state",
        description="Displays information about the current checkinnit state including last analyzed commit and stored chunks.",
    )
    status_parser.add_argument(
        "--json",
        action="store_true",
        help="Output status as JSON",
    )

    # config command
    config_parser = subparsers.add_parser(
        "config",
        help="View or modify checkinnit configuration",
        description="Configure checkinnit settings like the Ollama model to use.",
    )
    config_parser.add_argument(
        "--model", "-m",
        help="Set the Ollama model to use (e.g., llama3.2:3b, codellama:7b)",
    )
    config_parser.add_argument(
        "--base-url",
        help="Set the Ollama base URL (default: http://localhost:11434)",
    )
    config_parser.add_argument(
        "--show", "-s",
        action="store_true",
        help="Show current configuration",
    )

    # Parse arguments
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    # Route to appropriate command handler
    try:
        if args.command == "init":
            from .init import run_init
            run_init(force=args.force, install_hook=not args.no_hook)

        elif args.command == "analyze":
            from .analyze import run_analyze
            run_analyze(
                commit_sha=args.commit_sha,
                force=args.force,
                quiet=args.quiet,
                json_output=args.json,
            )

        elif args.command == "status":
            from .status import run_status
            run_status(json_output=args.json)

        elif args.command == "config":
            from .config import run_config
            run_config(
                model=args.model,
                base_url=args.base_url,
                show=args.show,
            )

    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(130)
    except Exception as e:
        # Log error silently and show user-friendly message
        _log_error(e)
        print(f"Error: {e}")
        sys.exit(1)


def _log_error(error: Exception):
    """Log error to .checkinnit/logs/events.log if available."""
    try:
        log_dir = Path.cwd() / ".checkinnit" / "logs"
        if log_dir.exists():
            import datetime
            log_file = log_dir / "events.log"
            timestamp = datetime.datetime.now().isoformat()
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(f"[{timestamp}] ERROR: {type(error).__name__}: {error}\n")
    except Exception:
        pass  # Silent fail - never crash on logging


if __name__ == "__main__":
    main()
