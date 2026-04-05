"""
Diff Parser Module

Parses unified diff text into semantic chunks suitable for
RAG storage and LLM reasoning in later phases.

Phase 1.5 Enhancements:
- Stable chunk IDs for deduplication and tracking
- Normalized code for better LLM reasoning
- Risk hints for security-sensitive code detection
- Line confidence tracking for modifications
"""

import hashlib
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Literal, Optional


# Risk keywords for security-sensitive code detection
RISK_KEYWORDS = {
    "security": [
        "auth", "password", "passwd", "secret", "credential",
        "token", "jwt", "oauth", "session", "cookie",
    ],
    "permissions": [
        "permission", "admin", "root", "sudo", "privilege",
        "role", "access", "acl",
    ],
    "injection": [
        "sql", "query", "exec", "eval", "execute",
        "shell", "command", "subprocess", "system",
    ],
    "crypto": [
        "encrypt", "decrypt", "hash", "cipher", "key",
        "private", "public", "certificate", "ssl", "tls",
    ],
    "data": [
        "pii", "ssn", "credit", "card", "bank",
        "email", "phone", "address",
    ],
}


def compute_chunk_id(file_path: str, content: str, line_start: int) -> str:
    """
    Compute a stable, unique ID for a chunk.

    Uses SHA256 hash of file path, content, and line start for uniqueness.
    This enables:
    - Deduplication across commits
    - Historical tracking ("this issue was flagged in commit X, chunk Y")
    - Confidence scoring in RAG retrieval

    Args:
        file_path: Path of the file containing the chunk.
        content: The chunk content.
        line_start: Starting line number for additional uniqueness.

    Returns:
        16-character hex string identifier.
    """
    h = hashlib.sha256()
    h.update(file_path.encode())
    h.update(content.encode())
    h.update(str(line_start).encode())
    return h.hexdigest()[:16]


def normalize_diff_content(content: str) -> str:
    """
    Normalize diff content by removing diff markers.

    LLMs reason much better on clean code without diff markers.
    This preserves the semantic meaning while removing syntactic noise.

    Args:
        content: Raw diff content with +/- markers.

    Returns:
        Normalized code without diff markers.
    """
    lines = []
    for line in content.split("\n"):
        # Skip the modification separator
        if line == "---":
            continue
        # Remove leading + or - markers
        if line.startswith("+") or line.startswith("-"):
            lines.append(line[1:])
        else:
            lines.append(line)
    return "\n".join(lines).strip()


def detect_risk_tags(content: str) -> list[str]:
    """
    Detect risk-related keywords in code content.

    This is a lightweight heuristic pass (no AI) that identifies
    potentially security-sensitive code for prioritization and filtering.

    Args:
        content: Code content to analyze.

    Returns:
        List of risk category tags (e.g., ["security", "injection"]).
    """
    content_lower = content.lower()
    detected_tags = []

    for category, keywords in RISK_KEYWORDS.items():
        for keyword in keywords:
            if keyword in content_lower:
                if category not in detected_tags:
                    detected_tags.append(category)
                break  # One match per category is enough

    return detected_tags


# Type alias for line confidence levels
LineConfidence = Literal["high", "medium"]


class ChunkType(Enum):
    """Types of semantic change chunks."""
    ADDITION = "addition"
    DELETION = "deletion"
    MODIFICATION = "modification"  # Related additions and deletions


@dataclass
class DiffHunk:
    """
    Represents a hunk from a unified diff.

    A hunk is a contiguous block of changes with context,
    marked by @@ -start,count +start,count @@ in unified diff format.
    """
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    header: str  # Optional function/class context from @@ line
    lines: list[str] = field(default_factory=list)


@dataclass
class SemanticChunk:
    """
    A semantic chunk represents a meaningful unit of code change.

    Chunks are designed to be self-contained enough for:
    - RAG vector storage
    - Rule-based analysis
    - LLM reasoning

    Phase 1.5 additions:
    - chunk_id: Stable identifier for deduplication and tracking
    - normalized_content: Clean code without diff markers for LLM reasoning
    - risk_tags: Security-related categories detected in the code
    - line_confidence: Reliability of line number tracking
    """
    chunk_type: ChunkType
    content: str  # Raw diff content with +/- markers
    line_start: int
    line_end: int
    context_header: Optional[str] = None  # e.g., "def process_user()"
    # Phase 1.5 fields
    chunk_id: str = ""  # Stable identifier (computed post-init)
    normalized_content: str = ""  # Clean code without diff markers
    risk_tags: list[str] = field(default_factory=list)  # ["security", "injection"]
    line_confidence: LineConfidence = "high"  # "high" for additions, "medium" for modifications
    file_path: str = ""  # Needed for chunk_id computation

    def __post_init__(self):
        """Compute derived fields after initialization."""
        # Compute stable chunk ID if not already set
        if not self.chunk_id and self.file_path:
            self.chunk_id = compute_chunk_id(
                self.file_path, self.content, self.line_start
            )
        # Compute normalized content if not already set
        if not self.normalized_content:
            self.normalized_content = normalize_diff_content(self.content)
        # Detect risk tags if not already set
        if not self.risk_tags:
            self.risk_tags = detect_risk_tags(self.content)

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        result = {
            "chunk_id": self.chunk_id,
            "chunk_type": self.chunk_type.value,
            "content": self.content,
            "normalized_content": self.normalized_content,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "line_confidence": self.line_confidence,
            "context_header": self.context_header,
        }
        # Only include risk_tags if non-empty (reduces noise)
        if self.risk_tags:
            result["risk_tags"] = self.risk_tags
        return result


@dataclass
class ParsedFileDiff:
    """Complete parsed diff for a single file."""
    file_path: str
    change_type: str
    hunks: list[DiffHunk]
    chunks: list[SemanticChunk]

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "file_path": self.file_path,
            "change_type": self.change_type,
            "chunk_count": len(self.chunks),
            "chunks": [c.to_dict() for c in self.chunks],
        }

    def get_additions(self) -> list[SemanticChunk]:
        """Get only addition chunks."""
        return [c for c in self.chunks if c.chunk_type == ChunkType.ADDITION]

    def get_deletions(self) -> list[SemanticChunk]:
        """Get only deletion chunks."""
        return [c for c in self.chunks if c.chunk_type == ChunkType.DELETION]

    def get_modifications(self) -> list[SemanticChunk]:
        """Get only modification chunks (related add/delete pairs)."""
        return [c for c in self.chunks if c.chunk_type == ChunkType.MODIFICATION]


class DiffParser:
    """
    Parses unified diff text into semantic chunks.

    The parser:
    1. Splits diff into hunks (@@...@@ sections)
    2. Groups consecutive additions/deletions into logical chunks
    3. Identifies related changes (modifications vs pure adds/deletes)

    Usage:
        parser = DiffParser()
        parsed = parser.parse(file_path, change_type, diff_text)
        for chunk in parsed.chunks:
            print(chunk.content)
    """

    # Regex patterns for parsing unified diff
    HUNK_HEADER_PATTERN = re.compile(
        r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$"
    )

    def __init__(self, context_lines: int = 3, min_chunk_lines: int = 1):
        """
        Initialize the parser.

        Args:
            context_lines: Number of context lines to include around changes.
            min_chunk_lines: Minimum lines to form a chunk (filters noise).
        """
        self.context_lines = context_lines
        self.min_chunk_lines = min_chunk_lines

    def parse(
        self,
        file_path: str,
        change_type: str,
        diff_text: str
    ) -> ParsedFileDiff:
        """
        Parse a file's diff into semantic chunks.

        Args:
            file_path: Path of the changed file.
            change_type: "A", "M", "D", or "R".
            diff_text: Raw unified diff text.

        Returns:
            ParsedFileDiff with hunks and semantic chunks.
        """
        hunks = self._parse_hunks(diff_text)
        chunks = self._extract_semantic_chunks(hunks, change_type, file_path)

        return ParsedFileDiff(
            file_path=file_path,
            change_type=change_type,
            hunks=hunks,
            chunks=chunks,
        )

    def _parse_hunks(self, diff_text: str) -> list[DiffHunk]:
        """
        Parse diff text into hunk objects.

        Args:
            diff_text: Raw unified diff text.

        Returns:
            List of DiffHunk objects.
        """
        hunks = []
        current_hunk = None

        lines = diff_text.split("\n")

        for line in lines:
            # Check for hunk header
            match = self.HUNK_HEADER_PATTERN.match(line)
            if match:
                # Save previous hunk
                if current_hunk:
                    hunks.append(current_hunk)

                # Parse hunk header
                old_start = int(match.group(1))
                old_count = int(match.group(2)) if match.group(2) else 1
                new_start = int(match.group(3))
                new_count = int(match.group(4)) if match.group(4) else 1
                header = match.group(5).strip()

                current_hunk = DiffHunk(
                    old_start=old_start,
                    old_count=old_count,
                    new_start=new_start,
                    new_count=new_count,
                    header=header,
                    lines=[],
                )
            elif current_hunk is not None:
                # Skip diff metadata lines
                if line.startswith("diff --git"):
                    continue
                if line.startswith("index "):
                    continue
                if line.startswith("--- ") or line.startswith("+++ "):
                    continue
                if line.startswith("Binary files"):
                    continue
                if line.startswith("\\ No newline"):
                    continue

                # Add line to current hunk
                current_hunk.lines.append(line)

        # Don't forget the last hunk
        if current_hunk:
            hunks.append(current_hunk)

        return hunks

    def _extract_semantic_chunks(
        self,
        hunks: list[DiffHunk],
        change_type: str,
        file_path: str
    ) -> list[SemanticChunk]:
        """
        Extract semantic chunks from parsed hunks.

        Groups consecutive additions and deletions into meaningful chunks.
        Identifies modifications (paired add/delete) vs pure additions/deletions.

        Args:
            hunks: List of parsed DiffHunk objects.
            change_type: File-level change type ("A", "M", "D", "R").
            file_path: Path of the file (for chunk ID computation).

        Returns:
            List of SemanticChunk objects.
        """
        chunks = []

        for hunk in hunks:
            hunk_chunks = self._process_hunk(hunk, change_type, file_path)
            chunks.extend(hunk_chunks)

        return chunks

    def _process_hunk(
        self,
        hunk: DiffHunk,
        change_type: str,
        file_path: str
    ) -> list[SemanticChunk]:
        """
        Process a single hunk into semantic chunks.

        Strategy:
        1. Identify consecutive groups of additions/deletions
        2. If deletions are immediately followed by additions, treat as modification
        3. Otherwise, create separate addition/deletion chunks

        Line confidence:
        - "high": Pure additions only (line numbers are exact)
        - "medium": Modifications (line numbers can drift due to deletions)

        Args:
            hunk: The DiffHunk to process.
            change_type: File-level change type.
            file_path: Path of the file (for chunk ID computation).

        Returns:
            List of SemanticChunk objects from this hunk.
        """
        chunks = []
        current_additions = []
        current_deletions = []
        current_line = hunk.new_start

        def flush_changes():
            """Flush accumulated changes into chunks."""
            nonlocal current_additions, current_deletions

            if current_deletions and current_additions:
                # Related changes - this is a modification
                # Line confidence is "medium" because deletions can cause drift
                content = self._format_modification(
                    current_deletions, current_additions
                )
                if self._is_significant(content):
                    chunks.append(SemanticChunk(
                        chunk_type=ChunkType.MODIFICATION,
                        content=content,
                        line_start=current_line - len(current_additions),
                        line_end=current_line - 1,
                        context_header=hunk.header or None,
                        file_path=file_path,
                        line_confidence="medium",  # Modifications can drift
                    ))
            else:
                # Pure additions - line confidence is "high"
                if current_additions:
                    content = "\n".join(current_additions)
                    if self._is_significant(content):
                        chunks.append(SemanticChunk(
                            chunk_type=ChunkType.ADDITION,
                            content=content,
                            line_start=current_line - len(current_additions),
                            line_end=current_line - 1,
                            context_header=hunk.header or None,
                            file_path=file_path,
                            line_confidence="high",  # Additions are exact
                        ))

                # Pure deletions - line confidence is "medium" (old file lines)
                if current_deletions:
                    content = "\n".join(current_deletions)
                    if self._is_significant(content):
                        chunks.append(SemanticChunk(
                            chunk_type=ChunkType.DELETION,
                            content=content,
                            line_start=hunk.old_start,
                            line_end=hunk.old_start + len(current_deletions) - 1,
                            context_header=hunk.header or None,
                            file_path=file_path,
                            line_confidence="medium",  # Old file lines
                        ))

            current_additions = []
            current_deletions = []

        for line in hunk.lines:
            if line.startswith("+"):
                # Addition line
                current_additions.append(line)
                current_line += 1
            elif line.startswith("-"):
                # Deletion line
                # If we have additions without preceding deletions, flush first
                if current_additions and not current_deletions:
                    flush_changes()
                current_deletions.append(line)
            else:
                # Context line - flush any accumulated changes
                flush_changes()
                current_line += 1

        # Flush remaining changes
        flush_changes()

        return chunks

    def _format_modification(
        self,
        deletions: list[str],
        additions: list[str]
    ) -> str:
        """
        Format a modification chunk showing both deleted and added lines.

        Args:
            deletions: Lines removed (with - prefix).
            additions: Lines added (with + prefix).

        Returns:
            Formatted string showing the change.
        """
        lines = []
        lines.extend(deletions)
        lines.append("---")  # Visual separator
        lines.extend(additions)
        return "\n".join(lines)

    def _is_significant(self, content: str) -> bool:
        """
        Check if a chunk is significant enough to keep.

        Filters out trivial changes like empty lines or whitespace-only changes.

        Args:
            content: The chunk content.

        Returns:
            True if the chunk should be kept.
        """
        # Remove diff markers and check what's left
        stripped = content.replace("+", "").replace("-", "").strip()

        # Filter out empty or whitespace-only chunks
        if not stripped or stripped == "---":
            return False

        # Count actual content lines
        lines = [
            line for line in content.split("\n")
            if line.strip() and line.strip() not in ("+", "-", "---")
        ]

        return len(lines) >= self.min_chunk_lines


def parse_file_diff(file_path: str, change_type: str, diff_text: str) -> ParsedFileDiff:
    """
    Convenience function to parse a file diff.

    Args:
        file_path: Path of the changed file.
        change_type: "A", "M", "D", or "R".
        diff_text: Raw unified diff text.

    Returns:
        ParsedFileDiff object.
    """
    parser = DiffParser()
    return parser.parse(file_path, change_type, diff_text)


def extract_chunks_simple(diff_text: str) -> list[str]:
    """
    Simple chunk extraction returning just the content strings.

    This is a convenience function for quick analysis that returns
    just the change content without metadata.

    Args:
        diff_text: Raw unified diff text.

    Returns:
        List of chunk content strings.
    """
    parser = DiffParser()
    parsed = parser.parse("", "M", diff_text)
    return [chunk.content for chunk in parsed.chunks]


if __name__ == "__main__":
    # Example usage with sample diff
    sample_diff = """@@ -10,6 +10,8 @@ def process_user(user):
     if user.is_admin:
         return admin_dashboard(user)

+    if not user.is_active:
+        raise HTTPException(403)
     return user_dashboard(user)

 @@ -25,7 +27,6 @@ def authenticate(request):
-    password = request.json['password']
+    password = request.json.get('password', '')
     if not password:
         raise ValueError("Password required")
"""

    print("Sample diff parsing demo:\n")

    parser = DiffParser()
    result = parser.parse("auth.py", "M", sample_diff)

    print(f"File: {result.file_path}")
    print(f"Change type: {result.change_type}")
    print(f"Chunks found: {len(result.chunks)}\n")

    for i, chunk in enumerate(result.chunks, 1):
        print(f"--- Chunk {i} ({chunk.chunk_type.value}) ---")
        print(f"Lines {chunk.line_start}-{chunk.line_end}")
        if chunk.context_header:
            print(f"Context: {chunk.context_header}")
        print(chunk.content)
        print()
