"""
checkinnit init - Initialize AI Code Intelligence Layer

Creates the .checkinnit/ directory structure alongside .git/
and configures the semantic understanding layer.
"""

import os
import sys
import stat
from pathlib import Path
from typing import Optional

from . import __version__

# Default configuration template
DEFAULT_CONFIG = """# checkinnit configuration
# AI-powered code intelligence layer using local Ollama
# No cloud dependency - runs entirely on your machine

llm:
  # Ollama settings (local LLM inference)
  ollama:
    model: llama3.2:3b
    base_url: http://localhost:11434

policy:
  block_on:
    - security_high
    - regression

memory:
  enabled: true
  similarity_threshold: 0.7

# Quick start:
#   1. Install Ollama: https://ollama.ai/download
#   2. Start Ollama:   ollama serve
#   3. Pull a model:   ollama pull llama3.2:3b
#   4. Run analysis:   checkinnit analyze HEAD
#
# Change model:
#   checkinnit config --model codellama:7b
"""

# Post-commit hook script (cross-platform compatible)
POST_COMMIT_HOOK = """#!/bin/sh
# checkinnit post-commit hook
# Automatically analyzes commits for risks and issues
# This hook NEVER blocks commits - failures are logged silently

# Run analysis in background, never fail
checkinnit analyze HEAD 2>/dev/null || python -m checkinnit analyze HEAD 2>/dev/null || true

exit 0
"""

# Windows batch version of the hook
POST_COMMIT_HOOK_WIN = """@echo off
REM checkinnit post-commit hook
REM Automatically analyzes commits for risks and issues
REM This hook NEVER blocks commits - failures are logged silently

checkinnit analyze HEAD 2>nul || python -m checkinnit analyze HEAD 2>nul || exit /b 0
exit /b 0
"""


def run_init(force: bool = False, install_hook: bool = True):
    """
    Initialize .checkinnit/ directory structure.

    Args:
        force: Reinitialize even if .checkinnit/ exists.
        install_hook: Whether to install the post-commit Git hook.
    """
    cwd = Path.cwd()

    # Step 1: Verify .git/ exists
    git_dir = cwd / ".git"
    if not git_dir.exists():
        print("Error: Not a Git repository (no .git/ found)")
        print("Run 'git init' first, then 'checkinnit init'")
        sys.exit(1)

    # Step 2: Check if .checkinnit/ already exists
    checkinnit_dir = cwd / ".checkinnit"
    if checkinnit_dir.exists() and not force:
        print(f"checkinnit already initialized in {checkinnit_dir}")
        print("Use --force to reinitialize")
        sys.exit(0)

    print(f"Initializing checkinnit in {cwd}")

    # Step 3: Create directory structure
    _create_directory_structure(checkinnit_dir)

    # Step 4: Write configuration files
    _write_config_files(checkinnit_dir)

    # Step 5: Initialize vector database
    _initialize_vector_db(checkinnit_dir)

    # Step 6: Install Git hook (optional)
    if install_hook:
        _install_git_hook(git_dir)

    # Step 7: Write version file
    version_file = checkinnit_dir / "version"
    version_file.write_text(__version__)

    print()
    print("Initialized checkinnit successfully!")
    print()
    print("Directory structure created:")
    print("  .checkinnit/")
    print("  +-- config.yaml")
    print("  +-- index/commit_memory/")
    print("  +-- state/")
    print("  +-- logs/")
    if install_hook:
        print("  +-- hooks/post-commit (installed to .git/hooks/)")
    else:
        print("  +-- hooks/")
    print()
    print("Next steps:")
    print("  1. Edit .checkinnit/config.yaml to customize settings")
    print("  2. Run 'checkinnit analyze' to analyze your latest commit")
    print("  3. Future commits will be analyzed automatically")


def _create_directory_structure(checkinnit_dir: Path):
    """Create the .checkinnit/ directory tree."""
    directories = [
        checkinnit_dir,
        checkinnit_dir / "index",
        checkinnit_dir / "index" / "commit_memory",
        checkinnit_dir / "state",
        checkinnit_dir / "logs",
        checkinnit_dir / "hooks",
    ]

    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
        print(f"  Created {directory.relative_to(checkinnit_dir.parent)}/")


def _write_config_files(checkinnit_dir: Path):
    """Write default configuration files."""
    # config.yaml
    config_file = checkinnit_dir / "config.yaml"
    config_file.write_text(DEFAULT_CONFIG)
    print(f"  Created {config_file.relative_to(checkinnit_dir.parent)}")

    # state/last_commit.txt
    last_commit_file = checkinnit_dir / "state" / "last_commit.txt"
    last_commit_file.write_text("")
    print(f"  Created {last_commit_file.relative_to(checkinnit_dir.parent)}")

    # state/tracked_branches.json
    tracked_branches_file = checkinnit_dir / "state" / "tracked_branches.json"
    tracked_branches_file.write_text('{"branches": ["main", "master"]}\n')
    print(f"  Created {tracked_branches_file.relative_to(checkinnit_dir.parent)}")

    # logs/events.log
    events_log = checkinnit_dir / "logs" / "events.log"
    events_log.write_text("")
    print(f"  Created {events_log.relative_to(checkinnit_dir.parent)}")


def _initialize_vector_db(checkinnit_dir: Path):
    """Initialize the FAISS vector database for commit memory."""
    index_dir = checkinnit_dir / "index" / "commit_memory"

    try:
        # Import existing Phase 2 memory module
        sys.path.insert(0, str(checkinnit_dir.parent))
        from memory import CommitMemory

        # Initialize memory with the new index directory
        memory = CommitMemory(index_dir=str(index_dir))
        print(f"  Initialized vector database in {index_dir.relative_to(checkinnit_dir.parent)}/")

    except ImportError as e:
        # Memory module not available - create placeholder
        print(f"  Note: Vector database will be initialized on first analyze")
        placeholder = index_dir / ".initialized"
        placeholder.write_text("pending")

    except Exception as e:
        print(f"  Warning: Could not initialize vector database: {e}")
        print(f"  The database will be created on first analyze")


def _install_git_hook(git_dir: Path):
    """Install the post-commit Git hook."""
    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(exist_ok=True)

    hook_file = hooks_dir / "post-commit"

    # Check if hook already exists
    if hook_file.exists():
        existing_content = hook_file.read_text()
        if "checkinnit" in existing_content:
            print("  Git hook already contains checkinnit (skipped)")
            return

        # Append to existing hook
        print("  Appending to existing post-commit hook")
        with open(hook_file, "a") as f:
            f.write("\n# checkinnit integration\n")
            f.write("checkinnit analyze HEAD 2>/dev/null || python -m checkinnit analyze HEAD 2>/dev/null || true\n")
    else:
        # Create new hook
        hook_file.write_text(POST_COMMIT_HOOK)
        print(f"  Installed Git hook: {hook_file.relative_to(git_dir.parent)}")

    # Make hook executable (Unix)
    try:
        current_mode = hook_file.stat().st_mode
        hook_file.chmod(current_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except Exception:
        pass  # Windows doesn't need this

    # Also save a copy in .checkinnit/hooks/
    checkinnit_hooks = git_dir.parent / ".checkinnit" / "hooks"
    checkinnit_hook_copy = checkinnit_hooks / "post-commit"
    checkinnit_hook_copy.write_text(POST_COMMIT_HOOK)


if __name__ == "__main__":
    run_init()
