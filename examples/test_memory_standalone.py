"""
Standalone Test: Commit Memory RAG System

Tests the full Phase 2 implementation with synthetic data.
No external repository required.

Prerequisites:
    pip install -r requirements.txt
    Add OPENAI_API_KEY to .env file (or export as environment variable)

Usage:
    python examples/test_memory_standalone.py
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from memory import (
    ChunkIngester,
    ChunkRetriever,
    CommitMemoryStore,
    get_store,
)


# =============================================================================
# Test Data: Synthetic Commits
# =============================================================================

def create_test_chunks():
    """Create synthetic chunks for testing all retrieval modes."""

    base_time = datetime.now() - timedelta(days=10)

    # Commit 1: Authentication changes (security-related)
    commit1_chunks = [
        {
            "chunk_id": "auth_login_001",
            "chunk_type": "modification",
            "content": "-    password = request.json['password']\n---\n+    password = request.json.get('password', '')",
            "normalized_content": "password = request.json.get('password', '')",
            "line_start": 15,
            "line_end": 15,
            "line_confidence": "medium",
            "risk_tags": ["security", "injection"],
            "file_path": "auth/login.py",
            "change_type": "M",
        },
        {
            "chunk_id": "auth_login_002",
            "chunk_type": "addition",
            "content": "+    if not validate_password(password):\n+        raise AuthenticationError('Invalid password format')",
            "normalized_content": "if not validate_password(password):\n    raise AuthenticationError('Invalid password format')",
            "line_start": 16,
            "line_end": 17,
            "line_confidence": "high",
            "risk_tags": ["security"],
            "file_path": "auth/login.py",
            "change_type": "M",
        },
    ]

    # Commit 2: Database query changes (injection risk)
    commit2_chunks = [
        {
            "chunk_id": "db_query_001",
            "chunk_type": "modification",
            "content": "-    query = f\"SELECT * FROM users WHERE id = {user_id}\"\n---\n+    query = \"SELECT * FROM users WHERE id = %s\"",
            "normalized_content": "query = \"SELECT * FROM users WHERE id = %s\"",
            "line_start": 42,
            "line_end": 42,
            "line_confidence": "medium",
            "risk_tags": ["injection", "security"],
            "file_path": "database/queries.py",
            "change_type": "M",
        },
        {
            "chunk_id": "db_query_002",
            "chunk_type": "addition",
            "content": "+    cursor.execute(query, (user_id,))",
            "normalized_content": "cursor.execute(query, (user_id,))",
            "line_start": 43,
            "line_end": 43,
            "line_confidence": "high",
            "risk_tags": ["injection"],
            "file_path": "database/queries.py",
            "change_type": "M",
        },
    ]

    # Commit 3: API endpoint (no security tags)
    commit3_chunks = [
        {
            "chunk_id": "api_users_001",
            "chunk_type": "addition",
            "content": "+@app.route('/api/users/<int:user_id>')\n+def get_user(user_id):\n+    user = User.query.get_or_404(user_id)\n+    return jsonify(user.to_dict())",
            "normalized_content": "@app.route('/api/users/<int:user_id>')\ndef get_user(user_id):\n    user = User.query.get_or_404(user_id)\n    return jsonify(user.to_dict())",
            "line_start": 50,
            "line_end": 53,
            "line_confidence": "high",
            "risk_tags": [],
            "file_path": "api/users.py",
            "change_type": "M",
        },
    ]

    # Commit 4: Permission checks (permissions tag)
    commit4_chunks = [
        {
            "chunk_id": "perms_check_001",
            "chunk_type": "addition",
            "content": "+def require_admin(func):\n+    @wraps(func)\n+    def wrapper(*args, **kwargs):\n+        if not current_user.is_admin:\n+            raise PermissionDenied('Admin access required')\n+        return func(*args, **kwargs)\n+    return wrapper",
            "normalized_content": "def require_admin(func):\n    @wraps(func)\n    def wrapper(*args, **kwargs):\n        if not current_user.is_admin:\n            raise PermissionDenied('Admin access required')\n        return func(*args, **kwargs)\n    return wrapper",
            "line_start": 10,
            "line_end": 16,
            "line_confidence": "high",
            "risk_tags": ["permissions", "security"],
            "file_path": "auth/decorators.py",
            "change_type": "M",
        },
    ]

    # Commit 5: Similar to commit 1 (for regression detection)
    commit5_chunks = [
        {
            "chunk_id": "auth_api_001",
            "chunk_type": "modification",
            "content": "-    token = request.headers['Authorization']\n---\n+    token = request.headers.get('Authorization', '')",
            "normalized_content": "token = request.headers.get('Authorization', '')",
            "line_start": 8,
            "line_end": 8,
            "line_confidence": "medium",
            "risk_tags": ["security"],
            "file_path": "api/auth.py",
            "change_type": "M",
        },
    ]

    return [
        ("commit_abc123", "Alice Developer", base_time, commit1_chunks),
        ("commit_def456", "Bob Engineer", base_time + timedelta(days=2), commit2_chunks),
        ("commit_ghi789", "Alice Developer", base_time + timedelta(days=4), commit3_chunks),
        ("commit_jkl012", "Charlie Admin", base_time + timedelta(days=6), commit4_chunks),
        ("commit_mno345", "Bob Engineer", base_time + timedelta(days=8), commit5_chunks),
    ]


# =============================================================================
# Test Functions
# =============================================================================

def test_ingestion():
    """Test: Ingest synthetic commits into RAG store."""
    print("\n" + "=" * 60)
    print("TEST 1: Ingestion")
    print("=" * 60)

    # Clear existing index for clean test
    store = get_store()
    store.clear()
    print("Cleared existing index")

    # Create ingester
    ingester = ChunkIngester(repo="test-repo")

    commits = create_test_chunks()
    total_chunks = 0

    for commit_sha, author, timestamp, chunks in commits:
        chunk_ids = ingester.ingest_chunks(
            chunks=chunks,
            commit_sha=commit_sha,
            author=author,
            timestamp=timestamp.isoformat(),
        )
        total_chunks += len(chunk_ids)
        print(f"  Ingested commit {commit_sha[:12]}: {len(chunk_ids)} chunks")

    print(f"\nTotal chunks ingested: {total_chunks}")
    print(f"Document count in store: {ingester.get_document_count()}")

    return total_chunks > 0


def test_similar_chunks():
    """Test A: Find similar past changes."""
    print("\n" + "=" * 60)
    print("TEST 2: Similar Past Changes (Vector Similarity)")
    print("=" * 60)

    retriever = ChunkRetriever()

    # Query 1: Find authentication-related code
    print("\nQuery: 'password validation and authentication'")
    results = retriever.find_similar(
        query="password validation and authentication",
        top_k=3,
    )

    print(f"Found {len(results)} results:")
    for i, r in enumerate(results, 1):
        print(f"\n  [{i}] Score: {r.similarity_score:.3f}")
        print(f"      File: {r.file_path}")
        print(f"      Chunk ID: {r.chunk_id}")
        print(f"      Risk tags: {r.risk_tags}")
        preview = r.normalized_content[:80].replace("\n", " ")
        print(f"      Preview: {preview}...")

    # Query 2: Find SQL query code
    print("\n\nQuery: 'SQL query database execute'")
    results = retriever.find_similar(
        query="SQL query database execute",
        top_k=2,
    )

    print(f"Found {len(results)} results:")
    for i, r in enumerate(results, 1):
        print(f"\n  [{i}] Score: {r.similarity_score:.3f}")
        print(f"      File: {r.file_path}")
        print(f"      Risk tags: {r.risk_tags}")

    return len(results) > 0


def test_risk_based_retrieval():
    """Test B: Risk-based history retrieval."""
    print("\n" + "=" * 60)
    print("TEST 3: Risk-Based History (Metadata Filtering)")
    print("=" * 60)

    retriever = ChunkRetriever()

    # Query 1: Security-related changes
    print("\nQuery: Security-related changes")
    results = retriever.find_security_changes(top_k=5)

    print(f"Found {len(results)} security-related chunks:")
    for i, r in enumerate(results, 1):
        print(f"  [{i}] {r.file_path} - {r.risk_tags}")

    # Query 2: Specific risk tags
    print("\n\nQuery: Chunks with 'injection' tag")
    results = retriever.find_by_risk(
        risk_tags=["injection"],
        top_k=5,
    )

    print(f"Found {len(results)} injection-related chunks:")
    for i, r in enumerate(results, 1):
        print(f"  [{i}] {r.file_path} - {r.risk_tags}")

    # Query 3: Multiple tags (permissions OR injection)
    print("\n\nQuery: Chunks with 'permissions' OR 'injection'")
    results = retriever.find_by_risk(
        risk_tags=["permissions", "injection"],
        top_k=5,
    )

    print(f"Found {len(results)} matching chunks:")
    for i, r in enumerate(results, 1):
        print(f"  [{i}] {r.file_path} - {r.risk_tags}")

    return len(results) > 0


def test_exact_chunk_lookup():
    """Test C: Exact chunk replay by ID."""
    print("\n" + "=" * 60)
    print("TEST 4: Exact Chunk Replay (ID Lookup)")
    print("=" * 60)

    retriever = ChunkRetriever()

    # Lookup specific chunk
    chunk_id = "auth_login_001"
    print(f"\nLooking up chunk: {chunk_id}")

    result = retriever.get_by_id(chunk_id)

    if result:
        print(f"  Found!")
        print(f"  File: {result.file_path}")
        print(f"  Lines: {result.line_start}-{result.line_end}")
        print(f"  Confidence: {result.line_confidence}")
        print(f"  Commit: {result.commit_sha}")
        print(f"  Author: {result.author}")
        print(f"  Risk tags: {result.risk_tags}")
        print(f"  Content:\n    {result.normalized_content}")
    else:
        print("  Not found!")

    # Lookup non-existent chunk
    print(f"\nLooking up non-existent chunk: 'does_not_exist'")
    result = retriever.get_by_id("does_not_exist")
    print(f"  Result: {result}")

    return result is None  # Should be None for non-existent


def test_chunk_history():
    """Test: Find historical occurrences of similar chunks."""
    print("\n" + "=" * 60)
    print("TEST 5: Chunk History (Regression Detection)")
    print("=" * 60)

    retriever = ChunkRetriever()

    # Find history for a specific chunk
    chunk_id = "auth_login_001"
    print(f"\nFinding similar patterns to chunk: {chunk_id}")

    history = retriever.get_history(chunk_id, top_k=3)

    print(f"Found {len(history)} similar historical patterns:")
    for i, r in enumerate(history, 1):
        print(f"\n  [{i}] Similarity: {r.similarity_score:.3f}")
        print(f"      Chunk: {r.chunk_id}")
        print(f"      File: {r.file_path}")
        print(f"      Commit: {r.commit_sha}")

    return True


def test_regression_detection():
    """Test: Detect potential regressions for a new chunk."""
    print("\n" + "=" * 60)
    print("TEST 6: Regression Detection")
    print("=" * 60)

    retriever = ChunkRetriever()

    # Simulate a new chunk that looks similar to past problematic code
    new_chunk = {
        "chunk_id": "new_auth_chunk",
        "normalized_content": "password = request.form.get('password', '')",
        "file_path": "new_module/auth.py",
    }

    print(f"\nChecking new chunk for potential regressions...")
    print(f"Content: {new_chunk['normalized_content']}")

    regressions = retriever.find_regressions(
        chunk=new_chunk,
        threshold=0.3,  # Lower threshold for testing
    )

    print(f"\nFound {len(regressions)} potential regressions:")
    for i, r in enumerate(regressions, 1):
        print(f"\n  [{i}] Similarity: {r.similarity_score:.3f}")
        print(f"      Past chunk: {r.chunk_id}")
        print(f"      File: {r.file_path}")
        print(f"      Risk tags: {r.risk_tags}")

    return True


def test_file_and_author_queries():
    """Test: Query by file path and author."""
    print("\n" + "=" * 60)
    print("TEST 7: File and Author Queries")
    print("=" * 60)

    retriever = ChunkRetriever()

    # Query by file
    print("\nQuery: Changes to 'auth/login.py'")
    results = retriever.find_by_file("auth/login.py", top_k=5)

    print(f"Found {len(results)} chunks:")
    for r in results:
        print(f"  - {r.chunk_id}: {r.chunk_type} (lines {r.line_start}-{r.line_end})")

    # Query by author
    print("\nQuery: Changes by 'Alice Developer'")
    results = retriever.find_by_author("Alice Developer", top_k=5)

    print(f"Found {len(results)} chunks:")
    for r in results:
        print(f"  - {r.file_path}: {r.chunk_type}")

    return True


def test_result_serialization():
    """Test: Verify results can be serialized to JSON."""
    print("\n" + "=" * 60)
    print("TEST 8: Result Serialization")
    print("=" * 60)

    import json

    retriever = ChunkRetriever()
    results = retriever.find_similar("authentication", top_k=1)

    if results:
        result_dict = results[0].to_dict()
        json_str = json.dumps(result_dict, indent=2)
        print(f"\nSerialized result:\n{json_str}")

        # Verify all expected fields are present
        expected_fields = [
            "chunk_id", "commit_sha", "file_path", "raw_content",
            "normalized_content", "line_start", "line_end",
            "line_confidence", "change_type", "chunk_type",
            "risk_tags", "repo", "author", "timestamp", "similarity_score"
        ]

        missing = [f for f in expected_fields if f not in result_dict]
        if missing:
            print(f"\nMissing fields: {missing}")
            return False

        print("\nAll expected fields present!")
        return True

    return False


# =============================================================================
# Main
# =============================================================================

def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("COMMIT MEMORY RAG SYSTEM - PHASE 2 TESTS")
    print("=" * 60)

    tests = [
        ("Ingestion", test_ingestion),
        ("Similar Chunks", test_similar_chunks),
        ("Risk-Based Retrieval", test_risk_based_retrieval),
        ("Exact Chunk Lookup", test_exact_chunk_lookup),
        ("Chunk History", test_chunk_history),
        ("Regression Detection", test_regression_detection),
        ("File and Author Queries", test_file_and_author_queries),
        ("Result Serialization", test_result_serialization),
    ]

    results = []
    for name, test_func in tests:
        try:
            passed = test_func()
            results.append((name, passed, None))
        except Exception as e:
            results.append((name, False, str(e)))

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, p, _ in results if p)
    total = len(results)

    for name, p, error in results:
        status = "PASS" if p else "FAIL"
        print(f"  {status}: {name}")
        if error:
            print(f"         Error: {error}")

    print(f"\nTotal: {passed}/{total} tests passed")

    return passed == total


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
