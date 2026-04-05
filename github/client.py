"""
GitHub API Client

Handles all GitHub API interactions with proper error handling,
rate limiting awareness, and logging.
"""

import logging
import os
import time
from dataclasses import dataclass
from typing import Any, Optional

import requests

logger = logging.getLogger(__name__)


class GitHubAPIError(Exception):
    """Base exception for GitHub API errors."""

    def __init__(self, message: str, status_code: Optional[int] = None, response: Optional[dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class RateLimitError(GitHubAPIError):
    """Raised when GitHub rate limit is exceeded."""

    def __init__(self, reset_time: int):
        super().__init__(f"Rate limit exceeded. Resets at {reset_time}")
        self.reset_time = reset_time


class AuthenticationError(GitHubAPIError):
    """Raised when authentication fails."""
    pass


class NotFoundError(GitHubAPIError):
    """Raised when resource is not found."""
    pass


@dataclass
class RateLimitInfo:
    """GitHub rate limit information."""
    limit: int
    remaining: int
    reset_time: int
    used: int


class GitHubClient:
    """
    GitHub API client with error handling and logging.

    Features:
    - Automatic retry on transient errors
    - Rate limit awareness
    - Comprehensive logging
    - Graceful error handling

    Usage:
        client = GitHubClient(token="ghp_xxx")
        pr = client.get_pull_request("owner", "repo", 123)
    """

    BASE_URL = "https://api.github.com"
    DEFAULT_TIMEOUT = 30
    MAX_RETRIES = 3
    RETRY_DELAY = 1.0

    def __init__(
        self,
        token: Optional[str] = None,
        timeout: int = DEFAULT_TIMEOUT,
        max_retries: int = MAX_RETRIES,
    ):
        """
        Initialize the GitHub client.

        Args:
            token: GitHub personal access token. If not provided,
                   uses GITHUB_TOKEN environment variable.
            timeout: Request timeout in seconds.
            max_retries: Maximum retry attempts for transient errors.
        """
        self.token = token or os.environ.get("GITHUB_TOKEN")
        if not self.token:
            raise AuthenticationError(
                "GitHub token required. Set GITHUB_TOKEN environment variable "
                "or pass token parameter."
            )

        self.timeout = timeout
        self.max_retries = max_retries
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github.v3+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })

        logger.info("GitHubClient initialized")

    def _request(
        self,
        method: str,
        endpoint: str,
        accept: Optional[str] = None,
        **kwargs
    ) -> requests.Response:
        """
        Make a request to the GitHub API with retry logic.

        Args:
            method: HTTP method (GET, POST, etc.).
            endpoint: API endpoint (e.g., "/repos/owner/repo/pulls/123").
            accept: Custom Accept header for specific content types.
            **kwargs: Additional arguments for requests.

        Returns:
            Response object.

        Raises:
            GitHubAPIError: On API errors.
            RateLimitError: When rate limited.
        """
        url = f"{self.BASE_URL}{endpoint}"

        headers = {}
        if accept:
            headers["Accept"] = accept

        last_error = None
        for attempt in range(self.max_retries):
            try:
                response = self._session.request(
                    method,
                    url,
                    headers=headers,
                    timeout=self.timeout,
                    **kwargs
                )

                # Check for rate limiting
                if response.status_code == 403:
                    remaining = response.headers.get("X-RateLimit-Remaining", "0")
                    if remaining == "0":
                        reset_time = int(response.headers.get("X-RateLimit-Reset", 0))
                        logger.warning(f"Rate limit exceeded. Resets at {reset_time}")
                        raise RateLimitError(reset_time)

                # Handle specific error codes
                if response.status_code == 401:
                    raise AuthenticationError("Invalid or expired GitHub token")

                if response.status_code == 404:
                    raise NotFoundError(f"Resource not found: {endpoint}")

                if response.status_code >= 500:
                    # Server error - retry
                    logger.warning(f"Server error {response.status_code}, attempt {attempt + 1}")
                    if attempt < self.max_retries - 1:
                        time.sleep(self.RETRY_DELAY * (attempt + 1))
                        continue
                    raise GitHubAPIError(
                        f"Server error: {response.status_code}",
                        status_code=response.status_code
                    )

                if response.status_code >= 400:
                    error_data = {}
                    try:
                        error_data = response.json()
                    except Exception:
                        pass
                    raise GitHubAPIError(
                        f"API error: {response.status_code} - {error_data.get('message', 'Unknown')}",
                        status_code=response.status_code,
                        response=error_data
                    )

                return response

            except requests.exceptions.Timeout:
                logger.warning(f"Request timeout, attempt {attempt + 1}")
                last_error = GitHubAPIError("Request timed out")
                if attempt < self.max_retries - 1:
                    time.sleep(self.RETRY_DELAY * (attempt + 1))
                    continue

            except requests.exceptions.ConnectionError as e:
                logger.warning(f"Connection error: {e}, attempt {attempt + 1}")
                last_error = GitHubAPIError(f"Connection error: {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.RETRY_DELAY * (attempt + 1))
                    continue

        raise last_error or GitHubAPIError("Request failed after retries")

    def get_rate_limit(self) -> RateLimitInfo:
        """
        Get current rate limit status.

        Returns:
            RateLimitInfo with limit details.
        """
        response = self._request("GET", "/rate_limit")
        data = response.json()
        core = data["resources"]["core"]

        return RateLimitInfo(
            limit=core["limit"],
            remaining=core["remaining"],
            reset_time=core["reset"],
            used=core["used"],
        )

    def get_pull_request(self, owner: str, repo: str, pr_number: int) -> dict:
        """
        Get pull request details.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: Pull request number.

        Returns:
            PR data dictionary.
        """
        logger.info(f"Fetching PR #{pr_number} from {owner}/{repo}")
        response = self._request("GET", f"/repos/{owner}/{repo}/pulls/{pr_number}")
        return response.json()

    def get_pull_request_diff(self, owner: str, repo: str, pr_number: int) -> str:
        """
        Get pull request diff in unified format.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: Pull request number.

        Returns:
            Unified diff text.
        """
        logger.info(f"Fetching diff for PR #{pr_number} from {owner}/{repo}")
        response = self._request(
            "GET",
            f"/repos/{owner}/{repo}/pulls/{pr_number}",
            accept="application/vnd.github.v3.diff"
        )
        return response.text

    def get_pull_request_files(self, owner: str, repo: str, pr_number: int) -> list[dict]:
        """
        Get list of files changed in a pull request.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: Pull request number.

        Returns:
            List of file change objects.
        """
        logger.info(f"Fetching files for PR #{pr_number} from {owner}/{repo}")
        response = self._request("GET", f"/repos/{owner}/{repo}/pulls/{pr_number}/files")
        return response.json()

    def post_pr_comment(self, owner: str, repo: str, pr_number: int, body: str) -> dict:
        """
        Post a comment on a pull request.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: Pull request number.
            body: Comment body (markdown).

        Returns:
            Created comment data.
        """
        logger.info(f"Posting comment on PR #{pr_number} in {owner}/{repo}")
        response = self._request(
            "POST",
            f"/repos/{owner}/{repo}/issues/{pr_number}/comments",
            json={"body": body}
        )
        return response.json()

    def post_review_comment(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        body: str,
        commit_sha: str,
        path: str,
        line: int,
        side: str = "RIGHT",
    ) -> dict:
        """
        Post an inline review comment on a specific line.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: Pull request number.
            body: Comment body.
            commit_sha: The SHA of the commit to comment on.
            path: File path relative to repository root.
            line: Line number in the diff.
            side: LEFT (old) or RIGHT (new).

        Returns:
            Created comment data.
        """
        logger.info(f"Posting review comment on {path}:{line} in PR #{pr_number}")
        response = self._request(
            "POST",
            f"/repos/{owner}/{repo}/pulls/{pr_number}/comments",
            json={
                "body": body,
                "commit_id": commit_sha,
                "path": path,
                "line": line,
                "side": side,
            }
        )
        return response.json()

    def create_pr_review(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        body: str,
        event: str = "COMMENT",
        comments: Optional[list[dict]] = None,
    ) -> dict:
        """
        Create a pull request review.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: Pull request number.
            body: Review body.
            event: APPROVE, REQUEST_CHANGES, or COMMENT.
            comments: Optional list of inline comments.

        Returns:
            Created review data.
        """
        logger.info(f"Creating review on PR #{pr_number} in {owner}/{repo}")
        payload = {
            "body": body,
            "event": event,
        }
        if comments:
            payload["comments"] = comments

        response = self._request(
            "POST",
            f"/repos/{owner}/{repo}/pulls/{pr_number}/reviews",
            json=payload
        )
        return response.json()

    def get_file_content(
        self,
        owner: str,
        repo: str,
        path: str,
        ref: Optional[str] = None
    ) -> str:
        """
        Get file content from repository.

        Args:
            owner: Repository owner.
            repo: Repository name.
            path: File path in repository.
            ref: Optional branch/tag/SHA.

        Returns:
            File content as string.
        """
        logger.info(f"Fetching file {path} from {owner}/{repo}")
        endpoint = f"/repos/{owner}/{repo}/contents/{path}"
        if ref:
            endpoint += f"?ref={ref}"

        response = self._request(
            "GET",
            endpoint,
            accept="application/vnd.github.v3.raw"
        )
        return response.text

    def close(self):
        """Close the session."""
        self._session.close()
        logger.info("GitHubClient session closed")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False
