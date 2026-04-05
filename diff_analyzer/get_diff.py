"""
Git Commit Diff Extraction Module

Extracts structured diff information from local Git commits.
Uses GitPython to interface with Git repositories.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from git import Repo
from git.exc import InvalidGitRepositoryError, BadName


@dataclass
class FileDiff:
    """Represents a single file's diff from a commit."""
    file_path: str
    change_type: str  # "A" (Added), "M" (Modified), "D" (Deleted), "R" (Renamed)
    diff: str
    old_path: Optional[str] = None  # For renamed files

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        result = {
            "file_path": self.file_path,
            "change_type": self.change_type,
            "diff": self.diff,
        }
        if self.old_path:
            result["old_path"] = self.old_path
        return result


@dataclass
class CommitDiff:
    """Represents the complete diff information for a commit."""
    commit_sha: str
    parent_sha: Optional[str]
    author: str
    message: str
    files: list[FileDiff]

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "commit_sha": self.commit_sha,
            "parent_sha": self.parent_sha,
            "author": self.author,
            "message": self.message,
            "files": [f.to_dict() for f in self.files],
        }


class CommitDiffExtractor:
    """
    Extracts diff information from Git commits.

    Usage:
        extractor = CommitDiffExtractor("/path/to/repo")
        diff = extractor.get_commit_diff("abc123")
        print(diff.to_dict())
    """

    # Map GitPython change types to our simplified codes
    CHANGE_TYPE_MAP = {
        "A": "A",  # Added
        "M": "M",  # Modified
        "D": "D",  # Deleted
        "R": "R",  # Renamed
        "C": "A",  # Copied (treat as added)
        "T": "M",  # Type changed (treat as modified)
    }

    def __init__(self, repo_path: str | Path):
        """
        Initialize the extractor with a local Git repository.

        Args:
            repo_path: Path to the local Git repository.

        Raises:
            InvalidGitRepositoryError: If the path is not a valid Git repo.
        """
        self.repo_path = Path(repo_path).resolve()
        try:
            self.repo = Repo(self.repo_path)
        except InvalidGitRepositoryError:
            raise InvalidGitRepositoryError(
                f"Not a valid Git repository: {self.repo_path}"
            )

    def get_commit_diff(self, commit_sha: str) -> CommitDiff:
        """
        Extract diff information for a specific commit.

        Args:
            commit_sha: The commit SHA (full or abbreviated).

        Returns:
            CommitDiff object containing all diff information.

        Raises:
            BadName: If the commit SHA is not found.
        """
        try:
            commit = self.repo.commit(commit_sha)
        except BadName:
            raise BadName(f"Commit not found: {commit_sha}")

        # Get parent commit (None for initial commit)
        parent = commit.parents[0] if commit.parents else None
        parent_sha = parent.hexsha if parent else None

        # Extract file diffs
        files = self._extract_file_diffs(commit, parent)

        return CommitDiff(
            commit_sha=commit.hexsha,
            parent_sha=parent_sha,
            author=f"{commit.author.name} <{commit.author.email}>",
            message=commit.message.strip(),
            files=files,
        )

    def _extract_file_diffs(self, commit, parent) -> list[FileDiff]:
        """
        Extract diff for each changed file in the commit.

        Args:
            commit: The Git commit object.
            parent: The parent commit object (or None for initial commit).

        Returns:
            List of FileDiff objects.
        """
        files = []

        if parent is None:
            # Initial commit - compare against empty tree
            diffs = commit.diff(None, create_patch=True, R=True)
            # For initial commit, all files are additions
            for diff_item in diffs:
                file_diff = self._create_file_diff(diff_item, is_initial=True)
                if file_diff:
                    files.append(file_diff)
        else:
            # Normal commit - compare with parent
            diffs = parent.diff(commit, create_patch=True, R=True)
            for diff_item in diffs:
                file_diff = self._create_file_diff(diff_item, is_initial=False)
                if file_diff:
                    files.append(file_diff)

        return files

    def _create_file_diff(self, diff_item, is_initial: bool) -> Optional[FileDiff]:
        """
        Create a FileDiff object from a GitPython diff item.

        Args:
            diff_item: GitPython Diff object.
            is_initial: Whether this is from an initial commit.

        Returns:
            FileDiff object or None if the diff should be skipped.
        """
        # Determine file path and change type
        if diff_item.new_file or is_initial:
            file_path = diff_item.b_path
            change_type = "A"
            old_path = None
        elif diff_item.deleted_file:
            file_path = diff_item.a_path
            change_type = "D"
            old_path = None
        elif diff_item.renamed:
            file_path = diff_item.b_path
            change_type = "R"
            old_path = diff_item.a_path
        else:
            # Modified file
            file_path = diff_item.b_path or diff_item.a_path
            change_type = "M"
            old_path = None

        # Extract the raw diff text
        try:
            diff_text = diff_item.diff
            if isinstance(diff_text, bytes):
                diff_text = diff_text.decode("utf-8", errors="replace")
        except Exception:
            diff_text = ""

        return FileDiff(
            file_path=file_path,
            change_type=change_type,
            diff=diff_text,
            old_path=old_path,
        )

    def get_recent_commits(self, count: int = 10) -> list[str]:
        """
        Get a list of recent commit SHAs.

        Args:
            count: Number of recent commits to return.

        Returns:
            List of commit SHA strings.
        """
        commits = list(self.repo.iter_commits(max_count=count))
        return [c.hexsha for c in commits]

    def get_commit_summary(self, commit_sha: str) -> dict:
        """
        Get a brief summary of a commit (without full diff).

        Args:
            commit_sha: The commit SHA.

        Returns:
            Dictionary with commit metadata.
        """
        commit = self.repo.commit(commit_sha)
        parent = commit.parents[0] if commit.parents else None

        # Count changed files by type
        file_stats = {"added": 0, "modified": 0, "deleted": 0, "renamed": 0}

        if parent:
            diffs = parent.diff(commit)
        else:
            diffs = commit.diff(None)

        for diff_item in diffs:
            if diff_item.new_file:
                file_stats["added"] += 1
            elif diff_item.deleted_file:
                file_stats["deleted"] += 1
            elif diff_item.renamed:
                file_stats["renamed"] += 1
            else:
                file_stats["modified"] += 1

        return {
            "commit_sha": commit.hexsha[:8],
            "author": commit.author.name,
            "date": commit.committed_datetime.isoformat(),
            "message": commit.message.strip().split("\n")[0],  # First line only
            "file_stats": file_stats,
        }


if __name__ == "__main__":
    import json
    import sys

    # Example usage
    if len(sys.argv) < 2:
        print("Usage: python get_diff.py <repo_path> [commit_sha]")
        print("  If commit_sha is omitted, shows recent commits.")
        sys.exit(1)

    repo_path = sys.argv[1]

    try:
        extractor = CommitDiffExtractor(repo_path)

        if len(sys.argv) >= 3:
            commit_sha = sys.argv[2]
            diff = extractor.get_commit_diff(commit_sha)
            print(json.dumps(diff.to_dict(), indent=2))
        else:
            print("Recent commits:")
            for sha in extractor.get_recent_commits(5):
                summary = extractor.get_commit_summary(sha)
                print(f"  {summary['commit_sha']} - {summary['message'][:50]}")

    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
