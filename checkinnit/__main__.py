"""
Entry point for running checkinnit as a module.

Usage:
    python -m checkinnit init
    python -m checkinnit analyze
    python -m checkinnit status
"""

from .cli import main

if __name__ == "__main__":
    main()
