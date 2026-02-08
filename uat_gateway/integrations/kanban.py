"""
Abstracted Kanban Integration (Epic 8 - Story 8.4)

Pluggable Kanban board integration for creating/updating cards
when tests fail. Supports multiple backends (Linear, GitHub Projects, etc.).
"""

import logging
from typing import Optional, Dict, Any, List
from abc import ABC, abstractmethod
from ..config import settings

logger = logging.getLogger(__name__)


class KanbanAdapter(ABC):
    """Abstract base class for Kanban board integrations.

    Implement this interface to add support for a new Kanban backend.
    """

    @abstractmethod
    async def create_card(
        self,
        title: str,
        description: str,
        status: str = "todo",
        labels: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """Create a new card in the Kanban board.

        Args:
            title: Card title
            description: Card description (markdown supported)
            status: Initial status (todo, in_progress, done, etc.)
            labels: List of labels to add
            metadata: Additional metadata for the card

        Returns:
            Card ID if created successfully, None otherwise
        """
        pass

    @abstractmethod
    async def update_card(
        self,
        card_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        add_labels: Optional[List[str]] = None
    ) -> bool:
        """Update an existing card.

        Args:
            card_id: ID of the card to update
            title: New title (optional)
            description: New description (optional)
            status: New status (optional)
            add_labels: Labels to add (optional)

        Returns:
            True if updated successfully, False otherwise
        """
        pass

    @abstractmethod
    async def add_comment(self, card_id: str, comment: str) -> bool:
        """Add a comment to a card.

        Args:
            card_id: ID of the card
            comment: Comment text

        Returns:
            True if added successfully, False otherwise
        """
        pass

    @abstractmethod
    async def find_card_by_title(self, title: str) -> Optional[str]:
        """Find a card by title.

        Args:
            title: Card title to search for

        Returns:
            Card ID if found, None otherwise
        """
        pass


class NullKanbanAdapter(KanbanAdapter):
    """Null adapter that does nothing.

    Used when Kanban integration is disabled or unavailable.
    """

    async def create_card(
        self,
        title: str,
        description: str,
        status: str = "todo",
        labels: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """No-op: returns None."""
        logger.debug(f"Kanban disabled: would create card '{title}'")
        return None

    async def update_card(
        self,
        card_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        add_labels: Optional[List[str]] = None
    ) -> bool:
        """No-op: returns False."""
        logger.debug(f"Kanban disabled: would update card '{card_id}'")
        return False

    async def add_comment(self, card_id: str, comment: str) -> bool:
        """No-op: returns False."""
        logger.debug(f"Kanban disabled: would comment on card '{card_id}'")
        return False

    async def find_card_by_title(self, title: str) -> Optional[str]:
        """No-op: returns None."""
        return None


class LinearKanbanAdapter(KanbanAdapter):
    """Linear integration for Kanban boards.

    Requires LINEAR_API_TOKEN environment variable.
    """

    def __init__(self, api_token: str, team_key: Optional[str] = None):
        """Initialize Linear adapter.

        Args:
            api_token: Linear API token
            team_key: Optional team key (defaults to user's default team)
        """
        self.api_token = api_token
        self.team_key = team_key
        self._client = None

    async def _get_client(self):
        """Get or create HTTP client."""
        if self._client is None:
            try:
                import httpx
                self._client = httpx.AsyncClient(
                    base_url="https://api.linear.app/graphql",
                    headers={"Authorization": self.api_token}
                )
            except ImportError:
                logger.warning("httpx not installed - Linear integration unavailable")
        return self._client

    async def create_card(
        self,
        title: str,
        description: str,
        status: str = "todo",
        labels: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """Create a Linear issue."""
        try:
            client = await self._get_client()
            if not client:
                return None

            # Build GraphQL mutation
            mutation = {
                "query": """
                mutation CreateIssue($title: String!, $description: String!, $teamKey: String) {
                    issueCreate(input: {title: $title, description: $description, teamKey: $teamKey}) {
                        issue {
                            id
                            identifier
                        }
                    }
                }
                """,
                "variables": {
                    "title": title,
                    "description": description,
                    "teamKey": self.team_key or "UAT"
                }
            }

            response = await client.post("", json=mutation)
            if response.status_code == 200:
                data = response.json()
                issue_id = data.get("data", {}).get("issueCreate", {}).get("issue", {}).get("id")
                logger.info(f"Created Linear issue: {issue_id}")
                return issue_id
            else:
                logger.warning(f"Failed to create Linear issue: {response.status_code}")
                return None

        except Exception as e:
            logger.warning(f"Error creating Linear issue: {e}")
            return None

    async def update_card(
        self,
        card_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        add_labels: Optional[List[str]] = None
    ) -> bool:
        """Update a Linear issue."""
        # TODO: Implement update mutation
        return False

    async def add_comment(self, card_id: str, comment: str) -> bool:
        """Add comment to Linear issue."""
        # TODO: Implement comment mutation
        return False

    async def find_card_by_title(self, title: str) -> Optional[str]:
        """Find Linear issue by title."""
        # TODO: Implement search query
        return None


class GitHubProjectsKanbanAdapter(KanbanAdapter):
    """GitHub Projects integration for Kanban boards.

    Requires GITHUB_TOKEN environment variable.
    """

    def __init__(self, token: str, owner: str, repo: str, project_number: int):
        """Initialize GitHub Projects adapter.

        Args:
            token: GitHub personal access token
            owner: Repository owner
            repo: Repository name
            project_number: Project number (not ID)
        """
        self.token = token
        self.owner = owner
        self.repo = repo
        self.project_number = project_number
        self._client = None

    async def _get_client(self):
        """Get or create HTTP client."""
        if self._client is None:
            try:
                import httpx
                self._client = httpx.AsyncClient(
                    base_url="https://api.github.com",
                    headers={"Authorization": f"token {self.token}"}
                )
            except ImportError:
                logger.warning("httpx not installed - GitHub integration unavailable")
        return self._client

    async def create_card(
        self,
        title: str,
        description: str,
        status: str = "todo",
        labels: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """Create a GitHub issue and add to project."""
        try:
            client = await self._get_client()
            if not client:
                return None

            # Create issue
            issue_data = {
                "title": title,
                "body": description,
                "labels": labels or []
            }

            response = await client.post(
                f"/repos/{self.owner}/{self.repo}/issues",
                json=issue_data
            )

            if response.status_code == 201:
                issue = response.json()
                issue_id = issue["id"]
                issue_number = issue["number"]
                logger.info(f"Created GitHub issue #{issue_number}")

                # TODO: Add issue to project
                return str(issue_id)
            else:
                logger.warning(f"Failed to create GitHub issue: {response.status_code}")
                return None

        except Exception as e:
            logger.warning(f"Error creating GitHub issue: {e}")
            return None

    async def update_card(
        self,
        card_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        add_labels: Optional[List[str]] = None
    ) -> bool:
        """Update GitHub issue."""
        # TODO: Implement update
        return False

    async def add_comment(self, card_id: str, comment: str) -> bool:
        """Add comment to GitHub issue."""
        # TODO: Implement comment
        return False

    async def find_card_by_title(self, title: str) -> Optional[str]:
        """Find GitHub issue by title."""
        # TODO: Implement search
        return None


class KanbanIntegration:
    """Main Kanban integration class.

    Selects and uses the appropriate adapter based on configuration.
    """

    def __init__(self):
        """Initialize Kanban integration."""
        self.adapter = self._create_adapter()

    def _create_adapter(self) -> KanbanAdapter:
        """Create the appropriate adapter based on configuration."""
        backend = getattr(settings, 'kanban_backend', '').lower()

        if backend == 'linear':
            api_token = getattr(settings, 'linear_api_token', '')
            if api_token:
                return LinearKanbanAdapter(
                    api_token=api_token,
                    team_key=getattr(settings, 'linear_team_key', None)
                )

        elif backend == 'github':
            token = getattr(settings, 'github_token', '')
            owner = getattr(settings, 'github_owner', '')
            repo = getattr(settings, 'github_repo', '')
            project_num = getattr(settings, 'github_project_number', 1)
            if token and owner and repo:
                return GitHubProjectsKanbanAdapter(token, owner, repo, project_num)

        # Default to null adapter (disabled)
        return NullKanbanAdapter()

    async def create_test_failure_card(
        self,
        test_id: str,
        project_name: str,
        failures: List[Dict[str, Any]],
        screenshot_urls: List[str]
    ) -> Optional[str]:
        """Create a Kanban card for test failures.

        Args:
            test_id: Test run ID
            project_name: Project name
            failures: List of failure details
            screenshot_urls: List of screenshot URLs

        Returns:
            Card ID if created successfully, None otherwise
        """
        if not failures:
            return None

        # Format failure details
        failure_text = "\n\n".join([
            f"**{f.get('step_description', 'Unknown Step')}**\n"
            f"Error: {f.get('error_message', 'Unknown error')}\n"
            for f in failures[:5]  # Limit to first 5 failures
        ])

        if len(failures) > 5:
            failure_text += f"\n\n... and {len(failures) - 5} more failures"

        # Add screenshot links
        if screenshot_urls:
            failure_text += "\n\n**Screenshots:**\n" + "\n".join(
                f"- {url}" for url in screenshot_urls[:3]
            )

        title = f"Test Failure: {project_name} (Run {test_id[:8]})"
        description = f"""## Test Run Failed

**Test ID:** `{test_id}`
**Project:** {project_name}
**Failures:** {len(failures)}

## Failure Details

{failure_text}

---

*Created by UAT Gateway*
"""

        return await self.adapter.create_card(
            title=title,
            description=description,
            status="todo",
            labels=["uat-failure", "automated"]
        )

    async def update_card_status(self, card_id: str, status: str) -> bool:
        """Update card status.

        Args:
            card_id: Card ID to update
            status: New status

        Returns:
            True if updated successfully
        """
        return await self.adapter.update_card(card_id, status=status)


# Global Kanban integration instance
_kanban_integration: Optional[KanbanIntegration] = None


def get_kanban_integration() -> KanbanIntegration:
    """Get or create the global Kanban integration instance.

    Returns:
        KanbanIntegration instance
    """
    global _kanban_integration

    if _kanban_integration is None:
        _kanban_integration = KanbanIntegration()

    return _kanban_integration


# Helper function for test failures
async def create_failure_card(
    test_id: str,
    project_name: str,
    failures: List[Dict[str, Any]],
    screenshot_urls: List[str]
) -> Optional[str]:
    """Create a Kanban card for test failures.

    This is a convenience function that handles the case where
    Kanban integration is disabled gracefully.

    Args:
        test_id: Test run ID
        project_name: Project name
        failures: List of failure details
        screenshot_urls: List of screenshot URLs

    Returns:
        Card ID if created successfully, None otherwise
    """
    try:
        integration = get_kanban_integration()
        return await integration.create_test_failure_card(
            test_id, project_name, failures, screenshot_urls
        )
    except Exception as e:
        logger.warning(f"Failed to create failure card: {e}")
        return None
