"""
MCP Integration for DevLayer (Epic 8 - Story 8.3)

Optional Model Context Protocol (MCP) client for connecting UAT Gateway
to DevLayer for human-in-the-loop testing.
"""

import asyncio
import json
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from ..config import settings

logger = logging.getLogger(__name__)


@dataclass
class MCPMessage:
    """MCP message format."""
    jsonrpc: str = "2.0"
    id: Optional[str] = None
    method: Optional[str] = None
    params: Optional[Dict[str, Any]] = None
    result: Optional[Any] = None
    error: Optional[Dict[str, Any]] = None


class DevLayerMCPClient:
    """MCP client for DevLayer integration.

    This client connects to DevLayer via MCP when ENABLE_DEVLAYER_MCP is true.
    It allows UAT Gateway to:
    - Send test results to DevLayer
    - Request human review on failures
    - Receive feedback from human reviewers

    The connection is optional - if MCP is unavailable, UAT Gateway works normally.
    """

    def __init__(self):
        """Initialize the MCP client."""
        self.enabled = getattr(settings, 'enable_devlayer_mcp', False)
        self.endpoint = getattr(settings, 'devlayer_mcp_endpoint', 'http://localhost:3000/mcp')
        self.api_key = getattr(settings, 'devlayer_api_key', None)
        self._connected = False
        self._client = None

    async def connect(self) -> bool:
        """Connect to DevLayer MCP server.

        Returns:
            True if connection successful, False otherwise
        """
        if not self.enabled:
            logger.info("DevLayer MCP integration disabled")
            return False

        try:
            import httpx

            self._client = httpx.AsyncClient(
                base_url=self.endpoint,
                headers={"Authorization": f"Bearer {self.api_key}"} if self.api_key else {},
                timeout=10.0
            )

            # Test connection with initialize call
            response = await self._client.post("", json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "name": "uat-gateway",
                    "version": "1.0.0"
                }
            })

            if response.status_code == 200:
                self._connected = True
                logger.info("Connected to DevLayer MCP server")
                return True
            else:
                logger.warning(f"Failed to connect to DevLayer: {response.status_code}")
                return False

        except ImportError:
            logger.warning("httpx not installed - MCP integration unavailable")
            return False
        except Exception as e:
            logger.warning(f"Failed to connect to DevLayer MCP: {e}")
            return False

    async def disconnect(self):
        """Disconnect from DevLayer MCP server."""
        if self._client:
            await self._client.aclose()
            self._client = None
        self._connected = False

    async def is_connected(self) -> bool:
        """Check if connected to DevLayer MCP server."""
        return self._connected and self._client is not None

    async def send_test_result(self, test_data: Dict[str, Any]) -> bool:
        """Send test result to DevLayer.

        Args:
            test_data: Test result data including:
                - test_id: Test run ID
                - status: completed/failed
                - journeys_passed: Number of passed journeys
                - journeys_failed: Number of failed journeys
                - failures: List of failure details
                - screenshots: List of screenshot URLs

        Returns:
            True if sent successfully, False otherwise
        """
        if not await self.is_connected():
            return False

        try:
            message = {
                "jsonrpc": "2.0",
                "id": "test_result",
                "method": "test/result",
                "params": {
                    "test_run_id": test_data.get("test_id"),
                    "status": test_data.get("status"),
                    "summary": {
                        "journeys_passed": test_data.get("journeys_passed", 0),
                        "journeys_failed": test_data.get("journeys_failed", 0),
                        "total_steps": test_data.get("total_steps", 0),
                        "steps_passed": test_data.get("steps_passed", 0),
                        "steps_failed": test_data.get("steps_failed", 0),
                    },
                    "failures": test_data.get("failures", []),
                    "screenshots": test_data.get("screenshots", [])
                }
            }

            response = await self._client.post("", json=message)
            if response.status_code == 200:
                logger.info(f"Sent test result {test_data.get('test_id')} to DevLayer")
                return True
            else:
                logger.warning(f"Failed to send test result: {response.status_code}")
                return False

        except Exception as e:
            logger.warning(f"Error sending test result to DevLayer: {e}")
            return False

    async def request_human_review(
        self,
        test_id: str,
        failure_details: List[Dict[str, Any]],
        screenshot_urls: List[str]
    ) -> Optional[str]:
        """Request human review for test failures.

        Args:
            test_id: Test run ID
            failure_details: List of failure details
            screenshot_urls: List of screenshot URLs

        Returns:
            Review ID if request successful, None otherwise
        """
        if not await self.is_connected():
            return None

        try:
            message = {
                "jsonrpc": "2.0",
                "id": "review_request",
                "method": "review/request",
                "params": {
                    "test_run_id": test_id,
                    "failures": failure_details,
                    "screenshots": screenshot_urls,
                    "priority": "high" if len(failure_details) > 3 else "normal"
                }
            }

            response = await self._client.post("", json=message)
            if response.status_code == 200:
                result = response.json()
                review_id = result.get("result", {}).get("review_id")
                logger.info(f"Requested human review {review_id} for test {test_id}")
                return review_id
            else:
                logger.warning(f"Failed to request review: {response.status_code}")
                return None

        except Exception as e:
            logger.warning(f"Error requesting human review: {e}")
            return None

    async def get_review_status(self, review_id: str) -> Optional[Dict[str, Any]]:
        """Get status of a human review request.

        Args:
            review_id: Review request ID

        Returns:
            Review status dict or None if unavailable
        """
        if not await self.is_connected():
            return None

        try:
            message = {
                "jsonrpc": "2.0",
                "id": "review_status",
                "method": "review/status",
                "params": {"review_id": review_id}
            }

            response = await self._client.post("", json=message)
            if response.status_code == 200:
                result = response.json()
                return result.get("result")
            else:
                return None

        except Exception as e:
            logger.warning(f"Error getting review status: {e}")
            return None

    async def send_heartbeat(self) -> bool:
        """Send heartbeat to DevLayer to keep connection alive.

        Returns:
            True if successful, False otherwise
        """
        if not await self.is_connected():
            return False

        try:
            message = {
                "jsonrpc": "2.0",
                "id": "heartbeat",
                "method": "ping",
                "params": {}
            }

            response = await self._client.post("", json=message)
            return response.status_code == 200

        except Exception:
            return False


# Global MCP client instance
_mcp_client: Optional[DevLayerMCPClient] = None


async def get_mcp_client() -> DevLayerMCPClient:
    """Get or create the global MCP client instance.

    Returns:
        DevLayerMCPClient instance
    """
    global _mcp_client

    if _mcp_client is None:
        _mcp_client = DevLayerMCPClient()
        await _mcp_client.connect()

    return _mcp_client


async def close_mcp_client():
    """Close the global MCP client connection."""
    global _mcp_client

    if _mcp_client:
        await _mcp_client.disconnect()
        _mcp_client = None


# Helper functions for common operations
async def send_test_results_to_devlayer(test_data: Dict[str, Any]) -> bool:
    """Send test results to DevLayer (if MCP is enabled).

    Args:
        test_data: Test result data

    Returns:
        True if sent successfully
    """
    try:
        client = await get_mcp_client()
        return await client.send_test_result(test_data)
    except Exception as e:
        logger.warning(f"Failed to send test results to DevLayer: {e}")
        return False


async def request_review_for_failures(
    test_id: str,
    failures: List[Dict[str, Any]],
    screenshots: List[str]
) -> Optional[str]:
    """Request human review for test failures (if MCP is enabled).

    Args:
        test_id: Test run ID
        failures: List of failure details
        screenshots: List of screenshot URLs

    Returns:
        Review ID if requested, None otherwise
    """
    try:
        client = await get_mcp_client()
        return await client.request_human_review(test_id, failures, screenshots)
    except Exception as e:
        logger.warning(f"Failed to request review: {e}")
        return None
