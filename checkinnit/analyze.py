"""
checkinnit analyze - Analyze Commits for Risks and Issues

Runs the AI analysis pipeline on a commit:
- Phase 1: Diff extraction and semantic chunking
- Phase 2: Historical context from memory (optional)
- Phase 3: LLM-powered code review
- Phase 5: Policy gate decision (PASS/WARN/FAIL)
"""

import json
import sys
import datetime
from pathlib import Path
from typing import Optional

from .utils import (
    load_config,
    get_checkinnit_dir,
    log_event,
    ensure_initialized,
)


def run_analyze(
    commit_sha: str = "HEAD",
    force: bool = False,
    quiet: bool = False,
    json_output: bool = False,
):
    """
    Analyze a commit for risks and issues.

    Args:
        commit_sha: Commit SHA to analyze (default: HEAD).
        force: Re-analyze even if already analyzed.
        quiet: Suppress detailed output.
        json_output: Output results as JSON.
    """
    # Ensure checkinnit is initialized
    checkinnit_dir = ensure_initialized()
    config = load_config(checkinnit_dir)

    # Resolve commit SHA
    resolved_sha = _resolve_commit_sha(commit_sha)
    if not resolved_sha:
        if not quiet:
            print(f"Error: Could not resolve commit: {commit_sha}")
        sys.exit(1)

    short_sha = resolved_sha[:7]

    # Check if already analyzed
    if not force and _is_already_analyzed(checkinnit_dir, resolved_sha):
        if not quiet:
            print(f"Commit {short_sha} already analyzed (use --force to re-analyze)")
        return

    if not quiet:
        print(f"Analyzing commit {short_sha}...")

    log_event(checkinnit_dir, f"Starting analysis of commit {resolved_sha}")

    try:
        # Run the analysis pipeline
        result = _run_analysis_pipeline(
            checkinnit_dir=checkinnit_dir,
            commit_sha=resolved_sha,
            config=config,
            quiet=quiet,
        )

        # Save state
        _save_analysis_state(checkinnit_dir, resolved_sha, result)

        # Output results
        if json_output:
            print(json.dumps(result, indent=2, default=str))
        elif not quiet:
            _print_summary(short_sha, result)

        log_event(checkinnit_dir, f"Analysis complete: {result.get('decision', 'UNKNOWN')}")

    except Exception as e:
        log_event(checkinnit_dir, f"Analysis failed: {e}")
        if not quiet:
            print(f"Analysis failed: {e}")
        sys.exit(1)


def _resolve_commit_sha(commit_ref: str) -> Optional[str]:
    """Resolve a commit reference to a full SHA."""
    try:
        from git import Repo
        repo = Repo(".")
        commit = repo.commit(commit_ref)
        return commit.hexsha
    except Exception:
        return None


def _is_already_analyzed(checkinnit_dir: Path, commit_sha: str) -> bool:
    """Check if a commit has already been analyzed."""
    state_file = checkinnit_dir / "state" / "analyzed_commits.json"
    if not state_file.exists():
        return False

    try:
        with open(state_file, "r") as f:
            analyzed = json.load(f)
        return commit_sha in analyzed.get("commits", [])
    except Exception:
        return False


def _run_analysis_pipeline(
    checkinnit_dir: Path,
    commit_sha: str,
    config: dict,
    quiet: bool = False,
) -> dict:
    """
    Run the complete analysis pipeline.

    Phase 1 -> Phase 2 -> Phase 3 -> Phase 5
    """
    result = {
        "commit_sha": commit_sha,
        "timestamp": datetime.datetime.now().isoformat(),
        "phases": {},
        "decision": None,
        "issues": [],
        "warnings": [],
    }

    # Add parent path for imports
    parent_dir = checkinnit_dir.parent
    if str(parent_dir) not in sys.path:
        sys.path.insert(0, str(parent_dir))

    # Phase 1: Extract diff and parse into chunks
    if not quiet:
        print("  [1/4] Extracting commit diff...")

    try:
        from diff_analyzer import CommitDiffExtractor, DiffParser

        extractor = CommitDiffExtractor(str(parent_dir))
        commit_diff = extractor.get_commit_diff(commit_sha)

        # Parse each file's diff into semantic chunks
        parser = DiffParser()
        chunks = []

        for file_diff in commit_diff.files:
            parsed = parser.parse(
                file_path=file_diff.file_path,
                change_type=file_diff.change_type,
                diff_text=file_diff.diff,
            )
            chunks.extend(parsed.chunks)

        chunk_dicts = [c.to_dict() for c in chunks]

        result["phases"]["diff_extraction"] = {
            "status": "success",
            "files_changed": len(commit_diff.files),
            "chunks_created": len(chunks),
        }

        if not quiet:
            print(f"      Found {len(commit_diff.files)} files, {len(chunks)} chunks")

    except ImportError as e:
        result["phases"]["diff_extraction"] = {"status": "error", "error": str(e)}
        raise RuntimeError(f"Phase 1 failed: diff_analyzer module not found: {e}")
    except Exception as e:
        result["phases"]["diff_extraction"] = {"status": "error", "error": str(e)}
        raise RuntimeError(f"Phase 1 failed: {e}")

    # Phase 2: Retrieve historical context (optional)
    historical_context = {}
    if config.get("memory", {}).get("enabled", True):
        if not quiet:
            print("  [2/4] Retrieving historical context...")

        try:
            from memory import CommitMemory

            index_dir = checkinnit_dir / "index" / "commit_memory"
            memory = CommitMemory(index_dir=str(index_dir))

            # Query for similar past issues
            for chunk in chunks[:10]:  # Limit to first 10 chunks
                similar = memory.query(
                    chunk.content,
                    k=3,
                    threshold=config.get("memory", {}).get("similarity_threshold", 0.7),
                )
                if similar:
                    historical_context[chunk.chunk_id] = similar

            result["phases"]["memory_lookup"] = {
                "status": "success",
                "contexts_found": len(historical_context),
            }

            if not quiet:
                print(f"      Found {len(historical_context)} historical contexts")

        except ImportError:
            result["phases"]["memory_lookup"] = {"status": "skipped", "reason": "memory module not available"}
            if not quiet:
                print("      Skipped (memory module not available)")
        except Exception as e:
            result["phases"]["memory_lookup"] = {"status": "error", "error": str(e)}
            if not quiet:
                print(f"      Warning: {e}")
    else:
        result["phases"]["memory_lookup"] = {"status": "disabled"}
        if not quiet:
            print("  [2/4] Historical context disabled")

    # Phase 3: Run LLM review
    if not quiet:
        print("  [3/4] Running AI code review...")

    try:
        from reviewer import ReviewEngine

        # Get Ollama configuration from config
        llm_config = config.get("llm", {})
        ollama_config = llm_config.get("ollama", {})

        engine = ReviewEngine(
            model=ollama_config.get("model", "llama3.2:3b"),
            ollama_base_url=ollama_config.get("base_url", "http://localhost:11434"),
        )

        review_result = engine.review_commit(
            chunks=chunk_dicts,
            historical_context=historical_context,
        )

        result["phases"]["llm_review"] = {
            "status": "success",
            "overall_risk": review_result.overall_risk,
            "confidence": review_result.confidence,
            "issues_found": len(review_result.issues),
            "positive_changes": len(review_result.positive_changes),
        }

        result["issues"] = [
            {
                "severity": issue.severity,
                "type": issue.issue_type,
                "file": issue.file_path,
                "summary": issue.summary,
            }
            for issue in review_result.issues
        ]

        if not quiet:
            print(f"      Risk: {review_result.overall_risk.upper()}, {len(review_result.issues)} issues")

    except ImportError as e:
        result["phases"]["llm_review"] = {"status": "error", "error": str(e)}
        raise RuntimeError(f"Phase 3 failed: reviewer module not found: {e}")
    except Exception as e:
        result["phases"]["llm_review"] = {"status": "error", "error": str(e)}
        raise RuntimeError(f"Phase 3 failed: {e}")

    # Phase 5: Apply policy gates
    if not quiet:
        print("  [4/4] Evaluating policy gates...")

    try:
        from policy import evaluate_merge, MergeDecision

        review_dict = review_result.to_dict()
        gate_result = evaluate_merge(
            review_result=review_dict,
            chunks=chunk_dicts,
            historical_context=historical_context,
        )

        result["phases"]["policy_gate"] = {
            "status": "success",
            "decision": gate_result.decision.value,
            "confidence_used": gate_result.confidence_used,
            "blocking_issues": len(gate_result.blocking_issues),
        }

        result["decision"] = gate_result.decision.value.upper()
        result["decision_reason"] = gate_result.reason

        if gate_result.warn_reasons:
            result["warnings"] = [str(r) for r in gate_result.warn_reasons]

        if not quiet:
            icon = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}.get(gate_result.decision.value, "???")
            print(f"      Decision: {icon}")

    except ImportError as e:
        result["phases"]["policy_gate"] = {"status": "error", "error": str(e)}
        result["decision"] = "UNKNOWN"
        if not quiet:
            print(f"      Skipped (policy module not available)")
    except Exception as e:
        result["phases"]["policy_gate"] = {"status": "error", "error": str(e)}
        result["decision"] = "UNKNOWN"
        if not quiet:
            print(f"      Warning: {e}")

    # Store chunks in memory for future context
    if config.get("memory", {}).get("enabled", True):
        try:
            from memory import CommitMemory

            index_dir = checkinnit_dir / "index" / "commit_memory"
            memory = CommitMemory(index_dir=str(index_dir))

            # Store chunks with their review context
            for chunk in chunks:
                memory.store(
                    content=chunk.content,
                    metadata={
                        "commit_sha": commit_sha,
                        "file_path": chunk.file_path,
                        "chunk_id": chunk.chunk_id,
                        "risk_tags": chunk.risk_tags,
                    },
                )

            memory.save()

        except Exception as e:
            log_event(checkinnit_dir, f"Failed to store chunks in memory: {e}")

    return result


def _save_analysis_state(checkinnit_dir: Path, commit_sha: str, result: dict):
    """Save the analysis state to disk."""
    state_dir = checkinnit_dir / "state"

    # Update last_commit.txt
    last_commit_file = state_dir / "last_commit.txt"
    last_commit_file.write_text(commit_sha)

    # Update analyzed_commits.json
    analyzed_file = state_dir / "analyzed_commits.json"
    if analyzed_file.exists():
        with open(analyzed_file, "r") as f:
            analyzed = json.load(f)
    else:
        analyzed = {"commits": [], "results": {}}

    if commit_sha not in analyzed["commits"]:
        analyzed["commits"].append(commit_sha)

    analyzed["results"][commit_sha] = {
        "timestamp": result["timestamp"],
        "decision": result["decision"],
        "issues_count": len(result.get("issues", [])),
    }

    # Keep only last 100 commits
    if len(analyzed["commits"]) > 100:
        old_commits = analyzed["commits"][:-100]
        analyzed["commits"] = analyzed["commits"][-100:]
        for old_sha in old_commits:
            analyzed["results"].pop(old_sha, None)

    with open(analyzed_file, "w") as f:
        json.dump(analyzed, f, indent=2)

    # Save full result for this commit
    results_dir = state_dir / "results"
    results_dir.mkdir(exist_ok=True)
    result_file = results_dir / f"{commit_sha[:12]}.json"
    with open(result_file, "w") as f:
        json.dump(result, f, indent=2, default=str)


def _print_summary(short_sha: str, result: dict):
    """Print a formatted summary of the analysis."""
    print()

    # Decision icon (ASCII-safe)
    decision = result.get("decision", "UNKNOWN")
    decision_icons = {
        "PASS": "[OK]",
        "WARN": "[!]",
        "FAIL": "[X]",
        "UNKNOWN": "[?]",
    }
    icon = decision_icons.get(decision, "[?]")

    print(f"{icon} Commit analyzed: {short_sha}")
    print(f"    Decision: {decision}")

    # Show issues if any
    issues = result.get("issues", [])
    if issues:
        high = sum(1 for i in issues if i.get("severity") == "high")
        medium = sum(1 for i in issues if i.get("severity") == "medium")
        low = sum(1 for i in issues if i.get("severity") == "low")

        print(f"  Issues: {len(issues)} ({high} high, {medium} medium, {low} low)")

        # Show first few issues
        for issue in issues[:3]:
            severity_icon = {"high": "!", "medium": "~", "low": "."}
            s_icon = severity_icon.get(issue.get("severity", ""), "?")
            print(f"    [{s_icon}] {issue.get('file', 'unknown')}: {issue.get('summary', '')[:50]}")

        if len(issues) > 3:
            print(f"    ... and {len(issues) - 3} more")

    # Show warnings
    warnings = result.get("warnings", [])
    if warnings:
        for warning in warnings[:2]:
            print(f"    [!] {warning}")

    # Show reason
    if result.get("decision_reason"):
        print(f"  Reason: {result['decision_reason']}")

    print()


if __name__ == "__main__":
    run_analyze()
