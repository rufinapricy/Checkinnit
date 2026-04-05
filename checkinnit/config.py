"""
checkinnit config - Configuration Management

View and modify checkinnit settings.
"""

from .utils import ensure_initialized, load_config, save_config


def run_config(
    model: str = None,
    base_url: str = None,
    show: bool = False,
):
    """
    View or modify checkinnit configuration.

    Args:
        model: Ollama model name to set.
        base_url: Ollama base URL to set.
        show: If True, show current configuration.
    """
    checkinnit_dir = ensure_initialized()
    config = load_config(checkinnit_dir)

    # Ensure llm section exists
    if "llm" not in config:
        config["llm"] = {}
    if "ollama" not in config["llm"]:
        config["llm"]["ollama"] = {}

    changes_made = False

    # Set model
    if model:
        config["llm"]["ollama"]["model"] = model
        print(f"Model set to: {model}")
        changes_made = True

    # Set base URL
    if base_url:
        config["llm"]["ollama"]["base_url"] = base_url
        print(f"Base URL set to: {base_url}")
        changes_made = True

    # Save changes
    if changes_made:
        save_config(checkinnit_dir, config)
        print("\nConfiguration saved.")

    # Show configuration (always show if no changes made, or if --show flag)
    if show or not changes_made:
        _print_config(config)


def _print_config(config: dict):
    """Print current configuration."""
    llm_config = config.get("llm", {})
    ollama_config = llm_config.get("ollama", {})

    model = ollama_config.get("model", "llama3.2:3b")
    base_url = ollama_config.get("base_url", "http://localhost:11434")

    print("\nCurrent Configuration")
    print("=" * 40)
    print(f"  Model:    {model}")
    print(f"  Base URL: {base_url}")

    memory_config = config.get("memory", {})
    memory_enabled = memory_config.get("enabled", True)
    print(f"\n  Memory:   {'enabled' if memory_enabled else 'disabled'}")

    print("\nUsage:")
    print("  checkinnit config --model <name>     Set model")
    print("  checkinnit config --base-url <url>   Set Ollama URL")
    print()
