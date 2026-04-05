"""
PR Review Orchestrator

Main orchestrator that ties all phases together for PR-based code review.
Handles the complete flow from fetching PR diff to posting review comments.
"""

import logging
import sys
from dataclasses import dataclass
from typing import Optional

from .client import GitHubClient, GitHubAPIError
from .diff_fetcher import PRDiffFetcher, PRDiff, parse_pr_url
from .comment_formatter import CommentFormatter, format_error_comment

logger = logging.getLogger(__name__)


@dataclass
class ReviewConfig:
    """Configuration for PR review."""
    # Ollama LLM settings (local inference)
    ollama_model: str = "llama3.2:3b"
    ollama_base_url: str = "http://localhost:11434"
    temperature: float = 0.0

    # Review settings
    use_memory: bool = True
    similarity_threshold: float = 0.3
    top_k_similar: int = 3

    # Output settings
    post_comment: bool = True
    include_positive: bool = True
    include_evidence: bool = True

    # Filtering
    skip_binary: bool = True
    skip_generated: bool = True

    # Phase 5: Policy settings
    enable_policy_gates: bool = True
    check_overrides: bool = True
    set_commit_status: bool = False  # Set GitHub commit status


class PRReviewOrchestrator:
    """
    Orchestrates the complete PR review flow.

    Coordinates:
    1. Fetching PR diff from GitHub
    2. Parsing diff into semantic chunks
    3. Retrieving historical context from memory
    4. Running LLM review
    5. Applying policy gates (Phase 5)
    6. Formatting and posting comment

    Features:
    - Graceful error handling at each stage
    - Comprehensive logging
    - Never crashes on malformed input

    Usage:
        orchestrator = PRReviewOrchestrator(github_token="ghp_xxx")
        result = orchestrator.review_pr("owner", "repo", 123)

        # Or with PR URL
        result = orchestrator.review_pr_url("https://github.com/owner/repo/pull/123")
    """

    def __init__(
        self,
        github_token: Optional[str] = None,
        config: Optional[ReviewConfig] = None,
    ):
        """
        Initialize the orchestrator.

        Args:
            github_token: GitHub token. Uses GITHUB_TOKEN env var if not provided.
            config: Review configuration. Uses defaults if not provided.
        """
        self.config = config or ReviewConfig()
        self._github_client = None
        self._github_token = github_token
        self._review_engine = None
        self._memory_store = None

        logger.info("PRReviewOrchestrator initialized")

    @property
    def github_client(self) -> GitHubClient:
        """Lazy-initialize GitHub client."""
        if self._github_client is None:
            self._github_client = GitHubClient(token=self._github_token)
        return self._github_client

    @property
    def review_engine(self):
        """Lazy-initialize review engine."""
        if self._review_engine is None:
            from reviewer import ReviewEngine
            self._review_engine = ReviewEngine(
                model=self.config.ollama_model,
                ollama_base_url=self.config.ollama_base_url,
                temperature=self.config.temperature,
            )
        return self._review_engine

    @property
    def memory_store(self):
        """Lazy-initialize memory store."""
        if self._memory_store is None and self.config.use_memory:
            try:
                from memory import get_store
                self._memory_store = get_store()
            except Exception as e:
                logger.warning(f"Could not initialize memory store: {e}")
                self._memory_store = False  # Mark as unavailable
        return self._memory_store if self._memory_store is not False else None

    def review_pr(
        self,
        owner: str,
        repo: str,
        pr_number: int,
    ) -> dict:
        """
        Review a pull request.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: Pull request number.

        Returns:
            Dict with:
                - success: bool
                - review_result: ReviewResult or None
                - comment_posted: bool
                - error: str or None
        """
        result = {
            "success": False,
            "review_result": None,
            "gate_result": None,  # Phase 5: Policy gate result
            "comment_posted": False,
            "error": None,
            "pr_info": None,
        }

        try:
            # Step 1: Fetch PR diff
            logger.info(f"Step 1: Fetching PR diff for {owner}/{repo}#{pr_number}")
            pr_diff = self._fetch_pr_diff(owner, repo, pr_number)
            result["pr_info"] = {
                "number": pr_diff.pr_info.number,
                "title": pr_diff.pr_info.title,
                "author": pr_diff.pr_info.author,
                "url": pr_diff.pr_info.url,
            }

            # Step 2: Parse diff into chunks
            logger.info("Step 2: Parsing diff into semantic chunks")
            chunks = self._parse_diff_to_chunks(pr_diff)

            if not chunks:
                logger.info("No reviewable chunks found in PR")
                result["success"] = True
                result["error"] = "No reviewable code changes found"
                return result

            logger.info(f"Parsed {len(chunks)} chunks from PR")

            # Step 3: Get historical context (optional)
            historical_context = None
            if self.config.use_memory and self.memory_store:
                logger.info("Step 3: Retrieving historical context")
                historical_context = self._get_historical_context(chunks)
            else:
                logger.info("Step 3: Skipping historical context (memory disabled or unavailable)")

            # Step 4: Run LLM review
            logger.info("Step 4: Running LLM code review")
            review_result = self._run_review(chunks, historical_context, pr_diff.pr_info)
            result["review_result"] = review_result

            # Step 5: Apply policy gates (Phase 5)
            gate_result = None
            if self.config.enable_policy_gates:
                logger.info("Step 5: Applying policy gates")
                gate_result = self._apply_policy_gates(
                    owner, repo, pr_number,
                    review_result, chunks, historical_context
                )
                result["gate_result"] = gate_result
            else:
                logger.info("Step 5: Skipping policy gates (disabled)")

            # Step 6: Format and post comment (optional)
            if self.config.post_comment:
                logger.info("Step 6: Posting review comment")
                comment_posted = self._post_review_comment(
                    owner, repo, pr_number, review_result, gate_result, pr_diff.pr_info.url
                )
                result["comment_posted"] = comment_posted

                # Set commit status if enabled
                if self.config.set_commit_status and gate_result:
                    self._set_commit_status(
                        owner, repo, pr_diff.pr_info.head_sha, gate_result
                    )
            else:
                logger.info("Step 6: Skipping comment posting (disabled)")

            result["success"] = True
            logger.info(f"PR review completed successfully for {owner}/{repo}#{pr_number}")

        except GitHubAPIError as e:
            logger.error(f"GitHub API error: {e}")
            result["error"] = str(e)
            self._post_error_comment(owner, repo, pr_number, e, "fetching PR data")

        except Exception as e:
            logger.error(f"Unexpected error during review: {e}", exc_info=True)
            result["error"] = str(e)
            self._try_post_error_comment(owner, repo, pr_number, e)

        return result

    def review_pr_url(self, url: str) -> dict:
        """
        Review a PR by URL.

        Args:
            url: GitHub PR URL.

        Returns:
            Review result dict.
        """
        try:
            owner, repo, pr_number = parse_pr_url(url)
            return self.review_pr(owner, repo, pr_number)
        except ValueError as e:
            return {
                "success": False,
                "review_result": None,
                "comment_posted": False,
                "error": str(e),
            }

    def _fetch_pr_diff(self, owner: str, repo: str, pr_number: int) -> PRDiff:
        """Fetch PR diff from GitHub."""
        fetcher = PRDiffFetcher(self.github_client)
        return fetcher.fetch_pr_diff(
            owner, repo, pr_number,
            skip_binary=self.config.skip_binary,
            skip_generated=self.config.skip_generated,
        )

    def _parse_diff_to_chunks(self, pr_diff: PRDiff) -> list[dict]:
        """Parse PR diff into semantic chunks."""
        from diff_analyzer import DiffParser

        parser = DiffParser()
        all_chunks = []

        for file in pr_diff.files:
            if not file.patch:
                continue

            try:
                # Map status to change type
                status_map = {
                    "added": "A",
                    "removed": "D",
                    "modified": "M",
                    "renamed": "R",
                }
                change_type = status_map.get(file.status, "M")

                parsed = parser.parse(file.filename, change_type, file.patch)

                for chunk in parsed.chunks:
                    chunk_dict = chunk.to_dict()
                    chunk_dict["file_path"] = file.filename
                    all_chunks.append(chunk_dict)

            except Exception as e:
                logger.warning(f"Failed to parse {file.filename}: {e}")
                continue

        return all_chunks

    def _get_historical_context(self, chunks: list[dict]) -> dict:
        """Retrieve historical context from memory store."""
        if not self.memory_store:
            return {}

        try:
            from memory import ChunkRetriever
            retriever = ChunkRetriever(store=self.memory_store)

            historical_context = {}
            for chunk in chunks:
                chunk_id = chunk.get("chunk_id", "")
                if not chunk_id:
                    continue

                try:
                    similar = retriever.find_similar_to_chunk(
                        chunk=chunk,
                        top_k=self.config.top_k_similar,
                    )

                    # Filter by threshold
                    matches = [
                        m.to_dict() if hasattr(m, "to_dict") else m
                        for m in similar
                        if (m.similarity_score if hasattr(m, "similarity_score")
                            else m.get("similarity_score", 0)) >= self.config.similarity_threshold
                    ]

                    if matches:
                        historical_context[chunk_id] = matches

                except Exception as e:
                    logger.warning(f"Failed to get history for chunk {chunk_id}: {e}")
                    continue

            logger.info(f"Retrieved historical context for {len(historical_context)} chunks")
            return historical_context

        except Exception as e:
            logger.warning(f"Failed to get historical context: {e}")
            return {}

    def _run_review(
        self,
        chunks: list[dict],
        historical_context: Optional[dict],
        pr_info,
    ):
        """Run LLM review on chunks."""
        commit_info = {
            "sha": pr_info.head_sha,
            "author": pr_info.author,
            "message": pr_info.title,
        }

        return self.review_engine.review_commit(
            chunks=chunks,
            historical_context=historical_context,
            commit_info=commit_info,
        )

    def _apply_policy_gates(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        review_result,
        chunks: list[dict],
        historical_context: Optional[dict],
    ):
        """
        Apply Phase 5 policy gates to determine merge decision.

        Returns:
            GateResult with PASS/WARN/FAIL decision.
        """
        try:
            from policy import evaluate_merge, detect_override, PRContext

            # Check for human overrides if enabled
            override_info = None
            if self.config.check_overrides:
                override_info = self._check_for_overrides(owner, repo, pr_number)
                if override_info:
                    logger.info(f"Override detected: {override_info.reason}")

            # Evaluate merge decision
            gate_result = evaluate_merge(
                review_result=review_result,
                chunks=chunks,
                historical_context=historical_context,
                override_info=override_info,
            )

            logger.info(f"Policy gate decision: {gate_result.decision} - {gate_result.reason}")
            return gate_result

        except ImportError as e:
            logger.warning(f"Policy module not available: {e}")
            return None
        except Exception as e:
            logger.error(f"Failed to apply policy gates: {e}")
            return None

    def _check_for_overrides(
        self,
        owner: str,
        repo: str,
        pr_number: int,
    ):
        """Check PR for human override indicators."""
        try:
            from policy import detect_override_from_labels_and_comments

            # Get PR labels
            pr_data = self.github_client.get_pull_request(owner, repo, pr_number)
            labels = [label.get("name", "") for label in pr_data.get("labels", [])]

            # Get PR comments
            comments = self._get_pr_comments(owner, repo, pr_number)

            return detect_override_from_labels_and_comments(labels, comments)

        except Exception as e:
            logger.warning(f"Failed to check for overrides: {e}")
            return None

    def _get_pr_comments(
        self,
        owner: str,
        repo: str,
        pr_number: int,
    ) -> list[dict]:
        """Get comments from a PR."""
        try:
            response = self.github_client._request(
                "GET",
                f"/repos/{owner}/{repo}/issues/{pr_number}/comments"
            )
            comments_data = response.json()

            return [
                {
                    "body": c.get("body", ""),
                    "user": c.get("user", {}).get("login", ""),
                    "created_at": c.get("created_at", ""),
                }
                for c in comments_data
            ]
        except Exception as e:
            logger.warning(f"Failed to get PR comments: {e}")
            return []

    def _set_commit_status(
        self,
        owner: str,
        repo: str,
        sha: str,
        gate_result,
    ):
        """Set GitHub commit status based on gate result."""
        try:
            from policy import MergeDecision

            # Map decision to status
            status_map = {
                MergeDecision.PASS: "success",
                MergeDecision.WARN: "success",  # Warn doesn't block
                MergeDecision.FAIL: "failure",
            }

            state = status_map.get(gate_result.decision, "pending")

            # Apply override - FAIL with override becomes success
            if gate_result.override_applied and gate_result.decision != MergeDecision.FAIL:
                state = "success"

            self.github_client._request(
                "POST",
                f"/repos/{owner}/{repo}/statuses/{sha}",
                json={
                    "state": state,
                    "description": gate_result.reason[:140],  # Max 140 chars
                    "context": "ai-code-reviewer/policy",
                }
            )

            logger.info(f"Set commit status to {state}")

        except Exception as e:
            logger.warning(f"Failed to set commit status: {e}")

    def _post_review_comment(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        review_result,
        gate_result,
        pr_url: str,
    ) -> bool:
        """Post review comment to PR including policy gate decision."""
        try:
            formatter = CommentFormatter(
                include_positive=self.config.include_positive,
                include_evidence=self.config.include_evidence,
            )

            # Format base review
            comment = formatter.format_review(review_result, pr_url)

            # Append policy gate decision if available
            if gate_result:
                gate_section = gate_result.format_for_comment()
                comment = comment + "\n\n---\n\n" + gate_section

            self.github_client.post_pr_comment(owner, repo, pr_number, comment)

            logger.info("Review comment posted successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to post review comment: {e}")
            return False

    def _post_error_comment(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        error: Exception,
        context: str,
    ):
        """Post error comment to PR."""
        if not self.config.post_comment:
            return

        try:
            comment = format_error_comment(error, context)
            self.github_client.post_pr_comment(owner, repo, pr_number, comment)
        except Exception as e:
            logger.error(f"Failed to post error comment: {e}")

    def _try_post_error_comment(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        error: Exception,
    ):
        """Try to post error comment, fail silently."""
        try:
            self._post_error_comment(owner, repo, pr_number, error, "running code review")
        except Exception:
            pass

    def close(self):
        """Clean up resources."""
        if self._github_client:
            self._github_client.close()


def review_pr(
    owner: str,
    repo: str,
    pr_number: int,
    github_token: Optional[str] = None,
    **config_kwargs,
) -> dict:
    """
    Convenience function to review a PR.

    Args:
        owner: Repository owner.
        repo: Repository name.
        pr_number: Pull request number.
        github_token: GitHub token.
        **config_kwargs: Additional config options.

    Returns:
        Review result dict.
    """
    config = ReviewConfig(**config_kwargs) if config_kwargs else None
    orchestrator = PRReviewOrchestrator(github_token=github_token, config=config)

    try:
        return orchestrator.review_pr(owner, repo, pr_number)
    finally:
        orchestrator.close()


def review_pr_url(url: str, github_token: Optional[str] = None, **config_kwargs) -> dict:
    """
    Convenience function to review a PR by URL.

    Args:
        url: GitHub PR URL.
        github_token: GitHub token.
        **config_kwargs: Additional config options.

    Returns:
        Review result dict.
    """
    config = ReviewConfig(**config_kwargs) if config_kwargs else None
    orchestrator = PRReviewOrchestrator(github_token=github_token, config=config)

    try:
        return orchestrator.review_pr_url(url)
    finally:
        orchestrator.close()


def main():
    """CLI entry point for PR review."""
    import argparse

    parser = argparse.ArgumentParser(description="AI Code Reviewer - PR Review")
    parser.add_argument("pr_url", help="GitHub PR URL to review")
    parser.add_argument("--no-comment", action="store_true", help="Don't post comment to PR")
    parser.add_argument("--no-memory", action="store_true", help="Don't use historical context")
    parser.add_argument("--model", default="llama3.2:3b", help="Ollama model name (default: llama3.2:3b)")
    parser.add_argument("--base-url", default="http://localhost:11434", help="Ollama base URL")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")

    args = parser.parse_args()

    # Setup logging
    level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Run review
    result = review_pr_url(
        args.pr_url,
        post_comment=not args.no_comment,
        use_memory=not args.no_memory,
        ollama_model=args.model,
        ollama_base_url=args.base_url,
    )

    # Output result
    if result["success"]:
        print("\n" + "=" * 50)
        print("Review completed successfully!")
        print("=" * 50)

        if result["review_result"]:
            review = result["review_result"]
            print(f"\nOverall Risk: {review.overall_risk.upper()}")
            print(f"Issues Found: {len(review.issues)}")
            print(f"  - High: {len(review.get_issues_by_severity('high'))}")
            print(f"  - Medium: {len(review.get_issues_by_severity('medium'))}")
            print(f"  - Low: {len(review.get_issues_by_severity('low'))}")

        # Phase 5: Show gate result
        if result.get("gate_result"):
            gate = result["gate_result"]
            print(f"\nPolicy Decision: {gate.decision.emoji} {gate.decision}")
            print(f"Reason: {gate.reason}")
            print(f"Confidence: {gate.confidence_used:.0%}")
            if gate.blocking_issues:
                print(f"Blocking Issues: {len(gate.blocking_issues)}")
            if gate.override_applied:
                print("Override: Applied")

        if result["comment_posted"]:
            print("\nComment posted to PR.")
        else:
            print("\nComment was not posted.")
    else:
        print(f"\nReview failed: {result['error']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
