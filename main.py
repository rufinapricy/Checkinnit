#!/usr/bin/env python3
"""
AI Code Reviewer - Phase 1: Commit Diff Analyzer

This script demonstrates the complete Phase 1 pipeline:
1. Load a local Git repository
2. Extract diff information from a commit
3. Parse diffs into semantic chunks

Usage:
    python main.py <repo_path> <commit_sha>
    python main.py <repo_path> --list          # List recent commits
    python main.py <repo_path> --last          # Analyze last commit

Example:
    python main.py ./sample_repo abc123f
    python main.py ./sample_repo --list
    python main.py ./sample_repo --last
"""

import argparse
import json
import sys
from pathlib import Path

from diff_analyzer.get_diff import CommitDiffExtractor
from diff_analyzer.parser import DiffParser


def analyze_commit(repo_path: str, commit_sha: str, output_format: str = "text") -> dict:
    """
    Analyze a single commit and return structured data.

    Args:
        repo_path: Path to the Git repository.
        commit_sha: The commit SHA to analyze.
        output_format: "text" for human-readable, "json" for machine-readable.

    Returns:
        Dictionary containing the complete analysis.
    """
    # Step 1: Extract raw diff from Git
    extractor = CommitDiffExtractor(repo_path)
    commit_diff = extractor.get_commit_diff(commit_sha)

    # Step 2: Parse each file's diff into semantic chunks
    parser = DiffParser()
    parsed_files = []

    for file_diff in commit_diff.files:
        parsed = parser.parse(
            file_path=file_diff.file_path,
            change_type=file_diff.change_type,
            diff_text=file_diff.diff,
        )
        parsed_files.append(parsed)

    # Step 3: Build structured output
    result = {
        "commit": {
            "sha": commit_diff.commit_sha,
            "short_sha": commit_diff.commit_sha[:8],
            "parent_sha": commit_diff.parent_sha,
            "author": commit_diff.author,
            "message": commit_diff.message,
        },
        "summary": {
            "total_files": len(parsed_files),
            "total_chunks": sum(len(pf.chunks) for pf in parsed_files),
            "files_added": sum(1 for pf in parsed_files if pf.change_type == "A"),
            "files_modified": sum(1 for pf in parsed_files if pf.change_type == "M"),
            "files_deleted": sum(1 for pf in parsed_files if pf.change_type == "D"),
            "files_renamed": sum(1 for pf in parsed_files if pf.change_type == "R"),
        },
        "files": [pf.to_dict() for pf in parsed_files],
    }

    return result


def print_analysis(result: dict) -> None:
    """Print analysis in human-readable format."""
    commit = result["commit"]
    summary = result["summary"]

    print("=" * 60)
    print(f"COMMIT ANALYSIS: {commit['short_sha']}")
    print("=" * 60)
    print(f"Author:  {commit['author']}")
    print(f"Message: {commit['message']}")
    if commit['parent_sha']:
        print(f"Parent:  {commit['parent_sha'][:8]}")
    print()

    print("SUMMARY:")
    print(f"  Files changed: {summary['total_files']}")
    print(f"    Added:    {summary['files_added']}")
    print(f"    Modified: {summary['files_modified']}")
    print(f"    Deleted:  {summary['files_deleted']}")
    print(f"    Renamed:  {summary['files_renamed']}")
    print(f"  Semantic chunks: {summary['total_chunks']}")
    print()

    print("FILES:")
    for file_data in result["files"]:
        change_icon = {
            "A": "[+]",
            "M": "[M]",
            "D": "[-]",
            "R": "[R]",
        }.get(file_data["change_type"], "[?]")

        print(f"\n  {change_icon} {file_data['file_path']}")
        print(f"      Chunks: {file_data['chunk_count']}")

        for i, chunk in enumerate(file_data["chunks"], 1):
            chunk_type = chunk["chunk_type"].upper()
            lines = f"L{chunk['line_start']}-{chunk['line_end']}"
            print(f"\n      Chunk {i} ({chunk_type}, {lines}):")

            if chunk.get("context_header"):
                print(f"      Context: {chunk['context_header']}")

            # Indent and display chunk content
            for line in chunk["content"].split("\n")[:10]:  # Limit preview
                print(f"        {line}")
            if len(chunk["content"].split("\n")) > 10:
                print("        ... (truncated)")

    print("\n" + "=" * 60)


def list_recent_commits(repo_path: str, count: int = 10) -> None:
    """List recent commits in the repository."""
    extractor = CommitDiffExtractor(repo_path)

    print(f"Recent commits in {repo_path}:\n")
    print(f"{'SHA':<10} {'Author':<20} {'Message':<40}")
    print("-" * 70)

    for sha in extractor.get_recent_commits(count):
        summary = extractor.get_commit_summary(sha)
        message = summary['message'][:38] + ".." if len(summary['message']) > 40 else summary['message']
        author = summary['author'][:18] + ".." if len(summary['author']) > 20 else summary['author']
        print(f"{summary['commit_sha']:<10} {author:<20} {message:<40}")


def main():
    parser = argparse.ArgumentParser(
        description="AI Code Reviewer - Phase 1: Commit Diff Analyzer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py ./my-repo abc123f          Analyze specific commit
  python main.py ./my-repo --last           Analyze most recent commit
  python main.py ./my-repo --list           List recent commits
  python main.py ./my-repo abc123 --json    Output as JSON
        """
    )

    parser.add_argument(
        "repo_path",
        help="Path to the local Git repository"
    )
    parser.add_argument(
        "commit_sha",
        nargs="?",
        help="Commit SHA to analyze"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List recent commits instead of analyzing"
    )
    parser.add_argument(
        "--last",
        action="store_true",
        help="Analyze the most recent commit"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format"
    )
    parser.add_argument(
        "--count",
        type=int,
        default=10,
        help="Number of commits to list (with --list)"
    )

    args = parser.parse_args()

    # Validate repo path
    repo_path = Path(args.repo_path)
    if not repo_path.exists():
        print(f"Error: Repository path does not exist: {repo_path}")
        sys.exit(1)

    try:
        if args.list:
            list_recent_commits(str(repo_path), args.count)

        elif args.last:
            extractor = CommitDiffExtractor(str(repo_path))
            recent = extractor.get_recent_commits(1)
            if not recent:
                print("Error: No commits found in repository")
                sys.exit(1)

            result = analyze_commit(str(repo_path), recent[0])

            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print_analysis(result)

        elif args.commit_sha:
            result = analyze_commit(str(repo_path), args.commit_sha)

            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print_analysis(result)

        else:
            parser.print_help()
            sys.exit(1)

    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
