"""
Example: Commit Memory RAG Usage

Demonstrates the full Phase 2 workflow:
1. Analyze commits with diff_analyzer
2. Ingest chunks into RAG memory
3. Query similar changes, risk-based history, and exact lookups

Prerequisites:
    pip install -r requirements.txt
    Add OPENAI_API_KEY to .env file (or export as environment variable)

Usage:
    python examples/memory_usage.py <repo_path>
"""

import json
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from diff_analyzer import CommitDiffExtractor, DiffParser
from memory import ChunkIngester, ChunkRetriever


def analyze_and_ingest(repo_path: str, num_commits: int = 5) -> list[str]:
    """
    Analyze recent commits and ingest them into memory.

    Args:
        repo_path: Path to the Git repository.
        num_commits: Number of recent commits to analyze.

    Returns:
        List of all ingested chunk IDs.
    """
    print(f"\n{'='*60}")
    print("PHASE 1: Analyzing Commits")
    print(f"{'='*60}")

    extractor = CommitDiffExtractor(repo_path)
    parser = DiffParser()

    # Get recent commits
    commits = extractor.get_recent_commits(num_commits)
    print(f"Found {len(commits)} recent commits")

    # Initialize ingester
    repo_name = Path(repo_path).name
    ingester = ChunkIngester(repo=repo_name)

    all_chunk_ids = []

    for commit_sha in commits:
        print(f"\nProcessing commit: {commit_sha[:8]}")

        try:
            # Get commit diff
            commit_diff = extractor.get_commit_diff(commit_sha)
            commit_info = extractor.get_commit_summary(commit_sha)

            # Parse each file
            parsed_files = []
            for file_diff in commit_diff.files:
                parsed = parser.parse(
                    file_path=file_diff.file_path,
                    change_type=file_diff.change_type,
                    diff_text=file_diff.diff,
                )
                parsed_files.append(parsed.to_dict())

            # Build commit data structure
            commit_data = {
                "commit": {
                    "sha": commit_sha,
                    "author": commit_info.get("author", "unknown"),
                    "timestamp": commit_info.get("date", ""),
                },
                "files": parsed_files,
            }

            # Count chunks
            chunk_count = sum(len(f.get("chunks", [])) for f in parsed_files)
            print(f"  Files: {len(parsed_files)}, Chunks: {chunk_count}")

            # Ingest into memory
            if chunk_count > 0:
                chunk_ids = ingester.ingest_commit(commit_data)
                all_chunk_ids.extend(chunk_ids)
                print(f"  Ingested {len(chunk_ids)} chunks")

        except Exception as e:
            print(f"  Error: {e}")

    print(f"\nTotal chunks ingested: {len(all_chunk_ids)}")
    return all_chunk_ids


def demo_retrieval():
    """Demonstrate all three retrieval modes."""
    print(f"\n{'='*60}")
    print("PHASE 2: Querying Memory")
    print(f"{'='*60}")

    retriever = ChunkRetriever()

    # A. Similar Past Changes
    print("\n--- A. Similar Past Changes ---")
    print("Query: 'authentication and user validation'")

    similar = retriever.find_similar(
        query="authentication and user validation",
        top_k=3,
    )

    if similar:
        for i, result in enumerate(similar, 1):
            print(f"\n  [{i}] Similarity: {result.similarity_score:.3f}")
            print(f"      File: {result.file_path}")
            print(f"      Commit: {result.commit_sha[:8]}")
            print(f"      Type: {result.chunk_type}")
            if result.risk_tags:
                print(f"      Risk: {result.risk_tags}")
            # Show first 100 chars of content
            preview = result.normalized_content[:100].replace("\n", " ")
            print(f"      Preview: {preview}...")
    else:
        print("  No similar chunks found")

    # B. Risk-Based History
    print("\n--- B. Risk-Based History ---")
    print("Query: Security-related changes")

    security = retriever.find_security_changes(top_k=3)

    if security:
        for i, result in enumerate(security, 1):
            print(f"\n  [{i}] File: {result.file_path}")
            print(f"      Commit: {result.commit_sha[:8]}")
            print(f"      Risk Tags: {result.risk_tags}")
            print(f"      Author: {result.author}")
    else:
        print("  No security-related chunks found")

    # C. Exact Chunk Replay
    print("\n--- C. Exact Chunk Replay ---")

    if similar:
        chunk_id = similar[0].chunk_id
        print(f"Looking up chunk: {chunk_id}")

        exact = retriever.get_by_id(chunk_id)
        if exact:
            print(f"  Found!")
            print(f"  File: {exact.file_path}")
            print(f"  Lines: {exact.line_start}-{exact.line_end}")
            print(f"  Confidence: {exact.line_confidence}")

            # Get history
            print(f"\n  Finding similar historical patterns...")
            history = retriever.get_history(chunk_id, top_k=2)
            if history:
                for h in history:
                    print(f"    - {h.file_path} @ {h.commit_sha[:8]} "
                          f"(similarity: {h.similarity_score:.3f})")
            else:
                print("    No historical patterns found")
    else:
        print("  No chunks to look up")


def demo_custom_queries():
    """Show additional query examples."""
    print(f"\n{'='*60}")
    print("Additional Query Examples")
    print(f"{'='*60}")

    retriever = ChunkRetriever()

    # Find by specific risk tags
    print("\n--- Find by Risk Tags ---")
    print("Query: ['injection', 'permissions']")

    risky = retriever.find_by_risk(
        risk_tags=["injection", "permissions"],
        top_k=3,
    )

    for result in risky:
        print(f"  - {result.file_path}: {result.risk_tags}")

    # Find by file
    print("\n--- Find by File ---")
    print("Query: 'auth.py'")

    by_file = retriever.find_by_file("auth.py", top_k=3)

    for result in by_file:
        print(f"  - Commit {result.commit_sha[:8]}: "
              f"{result.chunk_type} at lines {result.line_start}-{result.line_end}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python memory_usage.py <repo_path>")
        print("\nExample:")
        print("  python examples/memory_usage.py ./sample_repo")
        sys.exit(1)

    repo_path = sys.argv[1]

    # Check if repo exists
    if not Path(repo_path).exists():
        print(f"Error: Repository not found: {repo_path}")
        sys.exit(1)

    # Analyze and ingest
    chunk_ids = analyze_and_ingest(repo_path, num_commits=5)

    if not chunk_ids:
        print("\nNo chunks were ingested. Nothing to query.")
        sys.exit(0)

    # Demo retrieval
    demo_retrieval()

    # Additional examples
    demo_custom_queries()

    print(f"\n{'='*60}")
    print("Done! Index persisted to: index/commit_memory/")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
