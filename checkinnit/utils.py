"""
checkinnit utilities - Shared Helper Functions

Common utilities used across checkinnit commands.
"""

import datetime
import sys
from pathlib import Path
from typing import Optional

import yaml


def get_checkinnit_dir() -> Optional[Path]:
    """
    Get the .checkinnit/ directory path.

    Returns:
        Path to .checkinnit/ or None if not found.
    """
    cwd = Path.cwd()
    checkinnit_dir = cwd / ".checkinnit"

    if checkinnit_dir.exists() and checkinnit_dir.is_dir():
        return checkinnit_dir

    return None


def ensure_initialized() -> Path:
    """
    Ensure checkinnit is initialized, exit if not.

    Returns:
        Path to .checkinnit/ directory.
    """
    checkinnit_dir = get_checkinnit_dir()

    if checkinnit_dir is None:
        print("Error: checkinnit not initialized")
        print("Run 'checkinnit init' first")
        sys.exit(1)

    return checkinnit_dir


def load_config(checkinnit_dir: Path) -> dict:
    """
    Load configuration from config.yaml.

    Args:
        checkinnit_dir: Path to .checkinnit/ directory.

    Returns:
        Configuration dictionary.
    """
    config_file = checkinnit_dir / "config.yaml"

    if not config_file.exists():
        return {}

    try:
        with open(config_file, "r") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def save_config(checkinnit_dir: Path, config: dict):
    """
    Save configuration to config.yaml.

    Args:
        checkinnit_dir: Path to .checkinnit/ directory.
        config: Configuration dictionary.
    """
    config_file = checkinnit_dir / "config.yaml"

    with open(config_file, "w") as f:
        yaml.dump(config, f, default_flow_style=False)


def log_event(checkinnit_dir: Path, message: str, level: str = "INFO"):
    """
    Log an event to the events log.

    Args:
        checkinnit_dir: Path to .checkinnit/ directory.
        message: Log message.
        level: Log level (INFO, WARN, ERROR).
    """
    try:
        log_file = checkinnit_dir / "logs" / "events.log"
        timestamp = datetime.datetime.now().isoformat()

        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {level}: {message}\n")
    except Exception:
        pass  # Silent fail - never crash on logging


def get_version() -> str:
    """Get the installed checkinnit version."""
    from . import __version__
    return __version__


def get_stored_version(checkinnit_dir: Path) -> Optional[str]:
    """Get the version stored in .checkinnit/version."""
    version_file = checkinnit_dir / "version"

    if version_file.exists():
        return version_file.read_text().strip()

    return None


def is_git_repo() -> bool:
    """Check if current directory is a Git repository."""
    return (Path.cwd() / ".git").exists()


def get_current_branch() -> Optional[str]:
    """Get the current Git branch name."""
    try:
        from git import Repo
        repo = Repo(".")
        return repo.active_branch.name
    except Exception:
        return None


def get_head_sha() -> Optional[str]:
    """Get the current HEAD commit SHA."""
    try:
        from git import Repo
        repo = Repo(".")
        return repo.head.commit.hexsha
    except Exception:
        return None
