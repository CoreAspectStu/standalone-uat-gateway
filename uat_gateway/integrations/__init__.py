"""
UAT Gateway Integrations

Optional integrations with external services:
- DevLayer MCP: Human-in-the-loop testing
- Kanban boards: Issue tracking (Linear, GitHub Projects, etc.)
"""

from .mcp_client import (
    DevLayerMCPClient,
    get_mcp_client,
    close_mcp_client,
    send_test_results_to_devlayer,
    request_review_for_failures,
)

from .kanban import (
    KanbanAdapter,
    NullKanbanAdapter,
    LinearKanbanAdapter,
    GitHubProjectsKanbanAdapter,
    KanbanIntegration,
    get_kanban_integration,
    create_failure_card,
)

__all__ = [
    # MCP
    "DevLayerMCPClient",
    "get_mcp_client",
    "close_mcp_client",
    "send_test_results_to_devlayer",
    "request_review_for_failures",
    # Kanban
    "KanbanAdapter",
    "NullKanbanAdapter",
    "LinearKanbanAdapter",
    "GitHubProjectsKanbanAdapter",
    "KanbanIntegration",
    "get_kanban_integration",
    "create_failure_card",
]
