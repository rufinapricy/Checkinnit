"""
checkinnit status - Display Current State

Shows information about the checkinnit state including:
- Last analyzed commit
- Total chunks stored
- Last policy decision
- GitHub integration status
"""

import json
import sys
from pathlib import Path
from typing import Optional

from .utils import (
    load_config,
    get_checkinnit_dir,
    get_stored_version,
    get_current_branch,
    get_head_sha,
)


def run_status(json_output: bool = False):
    """
    Display current checkinnit state.

    Args:
        json_output: Output status as JSON.
    """
    checkinnit_dir = get_checkinnit_dir()

    if checkinnit_dir is None:
        if json_output:
            print(json.dumps({"initialized": False}))
        else:
            print("checkinnit not initialized")
            print("Run 'checkinnit init' to get started")
        return

    # Gather status information
    status = _gather_status(checkinnit_dir)

    if json_output:
        print(json.dumps(status, indent=2))
    else:
        _print_status(status)


def _gather_status(checkinnit_dir: Path) -> dict:
    """Gather all status information."""
    status = {
        "initialized": True,
        "version": get_stored_version(checkinnit_dir),
        "current_branch": get_current_branch(),
        "head_sha": get_head_sha(),
    }

    # Load config
    config = load_config(checkinnit_dir)
    status["config"] = {
        "llm_provider": config.get("llm", {}).get("provider", "unknown"),
        "llm_model": config.get("llm", {}).get("model", "unknown"),
        "memory_enabled": config.get("memory", {}).get("enabled", True),
        "github_enabled": config.get("github", {}).get("enabled", False),
    }

    # Get last analyzed commit
    last_commit_file = checkinnit_dir / "state" / "last_commit.txt"
    if last_commit_file.exists():
        last_commit = last_commit_file.read_text().strip()
        status["last_commit"] = last_commit[:7] if last_commit else None
        status["last_commit_full"] = last_commit if last_commit else None
    else:
        status["last_commit"] = None
        status["last_commit_full"] = None

    # Get analyzed commits info
    analyzed_file = checkinnit_dir / "state" / "analyzed_commits.json"
    if analyzed_file.exists():
        try:
            with open(analyzed_file, "r") as f:
                analyzed = json.load(f)

            status["commits_analyzed"] = len(analyzed.get("commits", []))

            # Get last decision
            if status["last_commit_full"] and status["last_commit_full"] in analyzed.get("results", {}):
                last_result = analyzed["results"][status["last_commit_full"]]
                status["last_decision"] = last_result.get("decision", "UNKNOWN")
                status["last_analysis_time"] = last_result.get("timestamp")
            else:
                status["last_decision"] = None
                status["last_analysis_time"] = None

        except Exception:
            status["commits_analyzed"] = 0
            status["last_decision"] = None
            status["last_analysis_time"] = None
    else:
        status["commits_analyzed"] = 0
        status["last_decision"] = None
        status["last_analysis_time"] = None

    # Get stored chunks count
    status["stored_chunks"] = _count_stored_chunks(checkinnit_dir)

    # Check if HEAD needs analysis
    if status["head_sha"] and status["last_commit_full"]:
        status["head_analyzed"] = status["head_sha"] == status["last_commit_full"]
    else:
        status["head_analyzed"] = False

    return status


def _count_stored_chunks(checkinnit_dir: Path) -> int:
    """Count the number of stored chunks in memory."""
    try:
        # Try to load memory and count
        index_dir = checkinnit_dir / "index" / "commit_memory"

        if not index_dir.exists():
            return 0

        # Check for FAISS index file
        index_file = index_dir / "index.faiss"
        if not index_file.exists():
            # Try alternative names
            for pattern in ["*.faiss", "*.index"]:
                files = list(index_dir.glob(pattern))
                if files:
                    break
            else:
                return 0

        # Try to load memory module to get count
        parent_dir = checkinnit_dir.parent
        if str(parent_dir) not in sys.path:
            sys.path.insert(0, str(parent_dir))

        try:
            from memory import CommitMemory
            memory = CommitMemory(index_dir=str(index_dir))
            return memory.count() if hasattr(memory, 'count') else 0
        except Exception:
            # Estimate from file size
            return 0

    except Exception:
        return 0


def _print_status(status: dict):
    """Print formatted status output."""
    print()
    print("checkinnit status")
    print("-" * 40)

    # Version and branch
    print(f"Version: {status.get('version', 'unknown')}")
    if status.get("current_branch"):
        print(f"Branch: {status['current_branch']}")

    print()

    # Analysis status
    last_commit = status.get("last_commit")
    if last_commit:
        print(f"Last commit analyzed: {last_commit}")
    else:
        print("Last commit analyzed: (none)")

    print(f"Commits analyzed: {status.get('commits_analyzed', 0)}")
    print(f"Stored chunks: {status.get('stored_chunks', 0)}")

    # Last decision with icon
    last_decision = status.get("last_decision")
    if last_decision:
        decision_icons = {
            "PASS": "[OK]",
            "WARN": "[!]",
            "FAIL": "[X]",
        }
        icon = decision_icons.get(last_decision, "")
        print(f"Last decision: {icon} {last_decision}")
    else:
        print("Last decision: (none)")

    print()

    # Configuration
    config = status.get("config", {})
    print(f"LLM: {config.get('llm_provider', 'unknown')}/{config.get('llm_model', 'unknown')}")
    print(f"Memory: {'enabled' if config.get('memory_enabled', True) else 'disabled'}")
    print(f"GitHub integration: {'enabled' if config.get('github_enabled', False) else 'disabled'}")

    print()

    # Pending analysis check
    if not status.get("head_analyzed", True):
        head_sha = status.get("head_sha", "")[:7]
        print(f"[!] HEAD ({head_sha}) has not been analyzed")
        print("    Run 'checkinnit analyze' to analyze it")
        print()


if __name__ == "__main__":
    run_status()
