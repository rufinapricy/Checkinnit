"""
Self-Review Script

Review the AI Code Reviewer project itself using local analysis.
Works WITHOUT GitHub - analyzes uncommitted changes or local commits.

Usage:
    # Review uncommitted changes (staged + unstaged)
    python examples/self_review.py

    # Review last local commit
    python examples/self_review.py --commit HEAD

    # Review specific commit
    python examples/self_review.py --commit abc123

    # Review with policy gates
    python examples/self_review.py --with-policy

Requirements:
    - Ollama running locally with codellama model
    - Git repository with changes to review
"""

import sys
import json
import argparse
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from diff_analyzer import CommitDiffExtractor, DiffParser
from reviewer import ReviewEngine


def get_working_diff(repo_path: str = ".") -> str:
    """
    Get diff of uncommitted changes (staged + unstaged).

    Args:
        repo_path: Path to git repository.

    Returns:
        Combined diff text.
    """
    from git import Repo

    repo = Repo(repo_path)

    # Get staged changes
    staged_diff = repo.git.diff("--cached")

    # Get unstaged changes
    unstaged_diff = repo.git.diff()

    # Combine both
    combined = ""
    if staged_diff:
        combined += f"# Staged Changes\n{staged_diff}\n"
    if unstaged_diff:
        combined += f"# Unstaged Changes\n{unstaged_diff}\n"

    return combined


def review_working_changes(with_policy: bool = False, verbose: bool = True):
    """
    Review uncommitted changes in the current repository.

    Args:
        with_policy: Whether to apply policy gates.
        verbose: Print detailed output.
    """
    print("\n" + "=" * 60)
    print("AI Code Reviewer - Self Review (Working Changes)")
    print("=" * 60)

    # Get uncommitted diff
    diff_text = get_working_diff(".")

    if not diff_text.strip():
        print("\nNo uncommitted changes found.")
        print("Try: python examples/self_review.py --commit HEAD")
        return None

    print(f"\nFound uncommitted changes ({len(diff_text)} bytes)")

    # Parse into chunks
    parser = DiffParser()
    chunks = parser.parse(diff_text)

    print(f"Parsed into {len(chunks)} semantic chunks")

    if verbose:
        print("\nChunks to review:")
        for i, chunk in enumerate(chunks[:5]):  # Show first 5
            print(f"  {i+1}. {chunk.file_path} ({chunk.chunk_type.value})")
        if len(chunks) > 5:
            print(f"  ... and {len(chunks) - 5} more")

    # Initialize review engine
    print("\nInitializing ReviewEngine (requires Ollama)...")
    try:
        engine = ReviewEngine()
    except Exception as e:
        print(f"\nError: Could not initialize ReviewEngine: {e}")
        print("\nMake sure Ollama is running:")
        print("  1. Install Ollama: https://ollama.ai")
        print("  2. Start Ollama service")
        print("  3. Pull model: ollama pull codellama")
        return None

    # Run review
    print("\nRunning AI review (this may take a moment)...")
    chunk_dicts = [c.to_dict() for c in chunks]

    try:
        result = engine.review_commit(
            chunks=chunk_dicts,
            historical_context={},  # No historical context for self-review
        )
    except Exception as e:
        print(f"\nError during review: {e}")
        return None

    # Display results
    print("\n" + "=" * 60)
    print("REVIEW RESULTS")
    print("=" * 60)

    print(f"\nOverall Risk: {result.overall_risk.upper()}")
    print(f"Confidence: {result.confidence:.0%}")
    print(f"Issues Found: {len(result.issues)}")
    print(f"Positive Changes: {len(result.positive_changes)}")

    if result.issues:
        print("\n--- Issues ---")
        for i, issue in enumerate(result.issues, 1):
            severity_icon = {"high": "!", "medium": "~", "low": "."}
            icon = severity_icon.get(issue.severity, "?")
            print(f"\n[{icon}] Issue {i}: {issue.summary}")
            print(f"    File: {issue.file_path}")
            print(f"    Severity: {issue.severity}")
            print(f"    Type: {issue.issue_type}")
            if issue.suggestion:
                print(f"    Suggestion: {issue.suggestion}")

    if result.positive_changes:
        print("\n--- Positive Changes ---")
        for change in result.positive_changes:
            print(f"  [+] {change.file_path}: {change.summary}")

    # Apply policy gates if requested
    if with_policy:
        print("\n" + "=" * 60)
        print("POLICY GATE EVALUATION")
        print("=" * 60)

        from policy import evaluate_merge, MergeDecision

        review_dict = result.to_dict()
        gate_result = evaluate_merge(
            review_result=review_dict,
            chunks=chunk_dicts,
            historical_context={},
        )

        decision_icon = {
            MergeDecision.PASS: "[PASS]",
            MergeDecision.WARN: "[WARN]",
            MergeDecision.FAIL: "[FAIL]",
        }

        print(f"\nDecision: {decision_icon.get(gate_result.decision, '???')} {gate_result.decision.name}")
        print(f"Reason: {gate_result.reason}")
        print(f"Confidence Used: {gate_result.confidence_used:.0%}")

        if gate_result.blocking_issues:
            print("\nBlocking Issues:")
            for issue in gate_result.blocking_issues:
                print(f"  - {issue.file_path}: {issue.summary}")

        if gate_result.warn_reasons:
            print("\nWarnings:")
            for reason in gate_result.warn_reasons:
                print(f"  - {reason.value}")

    return result


def review_commit(commit_sha: str, with_policy: bool = False, verbose: bool = True):
    """
    Review a specific local commit.

    Args:
        commit_sha: Commit SHA to review (e.g., "HEAD", "abc123").
        with_policy: Whether to apply policy gates.
        verbose: Print detailed output.
    """
    print("\n" + "=" * 60)
    print(f"AI Code Reviewer - Self Review (Commit: {commit_sha})")
    print("=" * 60)

    # Extract commit diff
    extractor = CommitDiffExtractor(".")

    try:
        commit_diff = extractor.get_commit_diff(commit_sha)
    except Exception as e:
        print(f"\nError: Could not get commit: {e}")
        return None

    print(f"\nCommit: {commit_diff.commit_sha[:8]}")
    print(f"Author: {commit_diff.author}")
    print(f"Message: {commit_diff.message[:80]}")
    print(f"Files changed: {len(commit_diff.files)}")

    # Combine file diffs
    combined_diff = ""
    for file_diff in commit_diff.files:
        combined_diff += f"\n--- {file_diff.file_path} ({file_diff.change_type}) ---\n"
        combined_diff += file_diff.diff

    # Parse into chunks
    parser = DiffParser()
    chunks = parser.parse(combined_diff)

    print(f"Parsed into {len(chunks)} semantic chunks")

    if verbose:
        print("\nChunks to review:")
        for i, chunk in enumerate(chunks[:5]):
            print(f"  {i+1}. {chunk.file_path} ({chunk.chunk_type.value})")
        if len(chunks) > 5:
            print(f"  ... and {len(chunks) - 5} more")

    # Initialize review engine
    print("\nInitializing ReviewEngine (requires Ollama)...")
    try:
        engine = ReviewEngine()
    except Exception as e:
        print(f"\nError: Could not initialize ReviewEngine: {e}")
        print("\nMake sure Ollama is running with codellama model.")
        return None

    # Run review
    print("\nRunning AI review (this may take a moment)...")
    chunk_dicts = [c.to_dict() for c in chunks]

    try:
        result = engine.review_commit(
            chunks=chunk_dicts,
            historical_context={},
        )
    except Exception as e:
        print(f"\nError during review: {e}")
        return None

    # Display results (same as above)
    print("\n" + "=" * 60)
    print("REVIEW RESULTS")
    print("=" * 60)

    print(f"\nOverall Risk: {result.overall_risk.upper()}")
    print(f"Confidence: {result.confidence:.0%}")
    print(f"Issues Found: {len(result.issues)}")
    print(f"Positive Changes: {len(result.positive_changes)}")

    if result.issues:
        print("\n--- Issues ---")
        for i, issue in enumerate(result.issues, 1):
            severity_icon = {"high": "!", "medium": "~", "low": "."}
            icon = severity_icon.get(issue.severity, "?")
            print(f"\n[{icon}] Issue {i}: {issue.summary}")
            print(f"    File: {issue.file_path}")
            print(f"    Severity: {issue.severity}")
            print(f"    Type: {issue.issue_type}")
            if issue.suggestion:
                print(f"    Suggestion: {issue.suggestion}")

    if result.positive_changes:
        print("\n--- Positive Changes ---")
        for change in result.positive_changes:
            print(f"  [+] {change.file_path}: {change.summary}")

    # Apply policy gates if requested
    if with_policy:
        print("\n" + "=" * 60)
        print("POLICY GATE EVALUATION")
        print("=" * 60)

        from policy import evaluate_merge, MergeDecision

        review_dict = result.to_dict()
        gate_result = evaluate_merge(
            review_result=review_dict,
            chunks=chunk_dicts,
            historical_context={},
        )

        decision_icon = {
            MergeDecision.PASS: "[PASS]",
            MergeDecision.WARN: "[WARN]",
            MergeDecision.FAIL: "[FAIL]",
        }

        print(f"\nDecision: {decision_icon.get(gate_result.decision, '???')} {gate_result.decision.name}")
        print(f"Reason: {gate_result.reason}")
        print(f"Confidence Used: {gate_result.confidence_used:.0%}")

        if gate_result.blocking_issues:
            print("\nBlocking Issues:")
            for issue in gate_result.blocking_issues:
                print(f"  - {issue.file_path}: {issue.summary}")

        if gate_result.warn_reasons:
            print("\nWarnings:")
            for reason in gate_result.warn_reasons:
                print(f"  - {reason.value}")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Review the AI Code Reviewer project locally"
    )
    parser.add_argument(
        "--commit", "-c",
        help="Review a specific commit (e.g., HEAD, abc123). If not specified, reviews uncommitted changes."
    )
    parser.add_argument(
        "--with-policy", "-p",
        action="store_true",
        help="Apply policy gates (PASS/WARN/FAIL) to the review"
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Reduce output verbosity"
    )
    parser.add_argument(
        "--json", "-j",
        action="store_true",
        help="Output results as JSON"
    )

    args = parser.parse_args()

    if args.commit:
        result = review_commit(
            commit_sha=args.commit,
            with_policy=args.with_policy,
            verbose=not args.quiet,
        )
    else:
        result = review_working_changes(
            with_policy=args.with_policy,
            verbose=not args.quiet,
        )

    if args.json and result:
        print("\n--- JSON Output ---")
        print(json.dumps(result.to_dict(), indent=2))

    if result:
        print("\n" + "=" * 60)
        print("Self-review complete!")
        print("=" * 60)


if __name__ == "__main__":
    main()
