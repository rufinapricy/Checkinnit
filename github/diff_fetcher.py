"""
PR Diff Fetcher

Fetches and parses PR diffs from GitHub, converting them to
the format expected by the diff_analyzer module.
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from .client import GitHubClient, GitHubAPIError

logger = logging.getLogger(__name__)


@dataclass
class PRInfo:
    """Pull request metadata."""
    number: int
    title: str
    author: str
    base_branch: str
    head_branch: str
    head_sha: str
    state: str
    url: str
    additions: int = 0
    deletions: int = 0
    changed_files: int = 0


@dataclass
class PRFile:
    """A file changed in a pull request."""
    filename: str
    status: str  # added, removed, modified, renamed
    additions: int
    deletions: int
    patch: Optional[str] = None  # Unified diff for this file
    previous_filename: Optional[str] = None  # For renamed files


@dataclass
class PRDiff:
    """Complete PR diff data."""
    pr_info: PRInfo
    files: list[PRFile] = field(default_factory=list)
    raw_diff: str = ""


class PRDiffFetcher:
    """
    Fetches and parses PR diffs from GitHub.

    Converts GitHub's PR diff format to the format expected
    by the diff_analyzer module.

    Usage:
        client = GitHubClient(token="ghp_xxx")
        fetcher = PRDiffFetcher(client)

        diff = fetcher.fetch_pr_diff("owner", "repo", 123)
        for file in diff.files:
            print(f"{file.filename}: +{file.additions} -{file.deletions}")
    """

    # File extensions to skip (binary, generated, etc.)
    SKIP_EXTENSIONS = {
        ".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg",
        ".woff", ".woff2", ".ttf", ".eot",
        ".zip", ".tar", ".gz", ".rar",
        ".pdf", ".doc", ".docx",
        ".lock", ".sum",
        ".min.js", ".min.css",
        ".map",
    }

    # Files to skip
    SKIP_FILES = {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "Cargo.lock",
        "poetry.lock",
        "Pipfile.lock",
        "composer.lock",
        "Gemfile.lock",
    }

    # Directories to skip
    SKIP_DIRS = {
        "node_modules/",
        "vendor/",
        "dist/",
        "build/",
        ".git/",
        "__pycache__/",
        ".venv/",
        "venv/",
    }

    def __init__(self, client: GitHubClient):
        """
        Initialize the diff fetcher.

        Args:
            client: GitHubClient instance.
        """
        self.client = client

    def fetch_pr_diff(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        skip_binary: bool = True,
        skip_generated: bool = True,
    ) -> PRDiff:
        """
        Fetch complete PR diff data.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: Pull request number.
            skip_binary: Skip binary files.
            skip_generated: Skip generated/lock files.

        Returns:
            PRDiff with PR info and file diffs.

        Raises:
            GitHubAPIError: On API errors.
        """
        logger.info(f"Fetching PR diff for {owner}/{repo}#{pr_number}")

        try:
            # Get PR info
            pr_data = self.client.get_pull_request(owner, repo, pr_number)
            pr_info = self._parse_pr_info(pr_data)

            # Get files
            files_data = self.client.get_pull_request_files(owner, repo, pr_number)
            files = self._parse_files(files_data, skip_binary, skip_generated)

            # Get raw diff
            raw_diff = self.client.get_pull_request_diff(owner, repo, pr_number)

            logger.info(f"Fetched {len(files)} files for PR #{pr_number}")

            return PRDiff(
                pr_info=pr_info,
                files=files,
                raw_diff=raw_diff,
            )

        except GitHubAPIError:
            raise
        except Exception as e:
            logger.error(f"Failed to fetch PR diff: {e}")
            raise GitHubAPIError(f"Failed to fetch PR diff: {e}")

    def _parse_pr_info(self, data: dict) -> PRInfo:
        """Parse PR info from API response."""
        return PRInfo(
            number=data["number"],
            title=data["title"],
            author=data["user"]["login"],
            base_branch=data["base"]["ref"],
            head_branch=data["head"]["ref"],
            head_sha=data["head"]["sha"],
            state=data["state"],
            url=data["html_url"],
            additions=data.get("additions", 0),
            deletions=data.get("deletions", 0),
            changed_files=data.get("changed_files", 0),
        )

    def _parse_files(
        self,
        files_data: list[dict],
        skip_binary: bool,
        skip_generated: bool,
    ) -> list[PRFile]:
        """Parse file list from API response."""
        files = []

        for file_data in files_data:
            filename = file_data["filename"]

            # Skip filtering
            if skip_binary and self._is_binary(filename):
                logger.debug(f"Skipping binary file: {filename}")
                continue

            if skip_generated and self._is_generated(filename):
                logger.debug(f"Skipping generated file: {filename}")
                continue

            files.append(PRFile(
                filename=filename,
                status=file_data["status"],
                additions=file_data.get("additions", 0),
                deletions=file_data.get("deletions", 0),
                patch=file_data.get("patch"),
                previous_filename=file_data.get("previous_filename"),
            ))

        return files

    def _is_binary(self, filename: str) -> bool:
        """Check if file is likely binary."""
        lower = filename.lower()
        return any(lower.endswith(ext) for ext in self.SKIP_EXTENSIONS)

    def _is_generated(self, filename: str) -> bool:
        """Check if file is generated/lock file."""
        # Check exact filename matches
        basename = filename.split("/")[-1]
        if basename in self.SKIP_FILES:
            return True

        # Check directory prefixes
        for skip_dir in self.SKIP_DIRS:
            if skip_dir in filename:
                return True

        return False

    def get_file_diffs_for_analyzer(
        self,
        pr_diff: PRDiff
    ) -> list[dict]:
        """
        Convert PR files to format expected by diff_analyzer.

        Args:
            pr_diff: PRDiff object.

        Returns:
            List of dicts with file_path, change_type, and diff_text.
        """
        result = []

        for file in pr_diff.files:
            if not file.patch:
                # No patch means binary or too large
                continue

            # Map GitHub status to our change types
            status_map = {
                "added": "A",
                "removed": "D",
                "modified": "M",
                "renamed": "R",
                "copied": "C",
            }

            change_type = status_map.get(file.status, "M")

            result.append({
                "file_path": file.filename,
                "change_type": change_type,
                "diff_text": file.patch,
            })

        return result

    def parse_raw_diff(self, raw_diff: str) -> list[dict]:
        """
        Parse raw unified diff into file sections.

        Useful when patches are not available from the files endpoint.

        Args:
            raw_diff: Raw unified diff text.

        Returns:
            List of dicts with file_path, change_type, diff_text.
        """
        result = []
        current_file = None
        current_diff_lines = []

        # Pattern to match diff header
        diff_header = re.compile(r"^diff --git a/(.*) b/(.*)$")
        new_file = re.compile(r"^new file mode")
        deleted_file = re.compile(r"^deleted file mode")
        rename_from = re.compile(r"^rename from (.*)$")

        lines = raw_diff.split("\n")

        for line in lines:
            # Check for new file section
            header_match = diff_header.match(line)
            if header_match:
                # Save previous file
                if current_file and current_diff_lines:
                    result.append({
                        "file_path": current_file["path"],
                        "change_type": current_file["type"],
                        "diff_text": "\n".join(current_diff_lines),
                    })

                # Start new file
                current_file = {
                    "path": header_match.group(2),
                    "type": "M",  # Default to modified
                }
                current_diff_lines = []
                continue

            if current_file:
                # Check for file type indicators
                if new_file.match(line):
                    current_file["type"] = "A"
                elif deleted_file.match(line):
                    current_file["type"] = "D"
                elif rename_from.match(line):
                    current_file["type"] = "R"

                # Collect diff lines (starting from @@)
                if line.startswith("@@") or current_diff_lines:
                    current_diff_lines.append(line)

        # Don't forget the last file
        if current_file and current_diff_lines:
            result.append({
                "file_path": current_file["path"],
                "change_type": current_file["type"],
                "diff_text": "\n".join(current_diff_lines),
            })

        return result


def parse_pr_url(url: str) -> tuple[str, str, int]:
    """
    Parse a GitHub PR URL into owner, repo, and PR number.

    Args:
        url: GitHub PR URL like "https://github.com/owner/repo/pull/123"

    Returns:
        Tuple of (owner, repo, pr_number)

    Raises:
        ValueError: If URL format is invalid.
    """
    pattern = r"github\.com/([^/]+)/([^/]+)/pull/(\d+)"
    match = re.search(pattern, url)

    if not match:
        raise ValueError(f"Invalid GitHub PR URL: {url}")

    return match.group(1), match.group(2), int(match.group(3))
