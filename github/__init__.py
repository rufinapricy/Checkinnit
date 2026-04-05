"""
GitHub PR Integration Module

Phase 4: GitHub API integration for PR-based code reviews.

This module provides:
- GitHub API client for PR operations
- PR diff fetching and parsing
- Comment formatting and posting

Components:
- GitHubClient: Core API client with error handling
- PRDiffFetcher: Fetch and parse PR diffs
- CommentFormatter: Format review results as PR comments

Usage:
    from github import GitHubClient, PRDiffFetcher, CommentFormatter

    client = GitHubClient(token="ghp_xxx")
    fetcher = PRDiffFetcher(client)

    # Get PR diff
    diff_data = fetcher.fetch_pr_diff("owner", "repo", 123)

    # Format and post comment
    formatter = CommentFormatter()
    comment = formatter.format_review(review_result)
    client.post_pr_comment("owner", "repo", 123, comment)
"""

from .client import GitHubClient, GitHubAPIError
from .diff_fetcher import PRDiffFetcher, PRInfo, PRDiff, parse_pr_url
from .comment_formatter import CommentFormatter, format_error_comment
from .orchestrator import (
    PRReviewOrchestrator,
    ReviewConfig,
    review_pr,
    review_pr_url,
)

__all__ = [
    # Client
    "GitHubClient",
    "GitHubAPIError",
    # Diff fetching
    "PRDiffFetcher",
    "PRInfo",
    "PRDiff",
    "parse_pr_url",
    # Comment formatting
    "CommentFormatter",
    "format_error_comment",
    # Orchestrator
    "PRReviewOrchestrator",
    "ReviewConfig",
    "review_pr",
    "review_pr_url",
]
