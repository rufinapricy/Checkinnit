"""
checkinnit - Git-native AI Code Intelligence Layer

A CLI tool that initializes and manages an AI-powered code intelligence
layer alongside Git. Think "git init" but for semantic understanding,
risk detection, and memory.

Usage:
    checkinnit init              # Initialize .checkinnit/ in current repo
    checkinnit analyze           # Analyze HEAD commit
    checkinnit status            # Show current state
    checkinnit config --model X  # Set Ollama model

This tool:
- Lives next to .git/, not inside it
- Tracks meaning, not version history
- Is safe, non-intrusive, and developer-friendly
- Never blocks commits or modifies Git history
"""

__version__ = "0.2.0"
__author__ = "AI Code Reviewer"

from .cli import main

__all__ = ["main", "__version__"]
