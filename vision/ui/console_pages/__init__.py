"""Redesigned workspace pages for VISION Neural Command Center."""

from vision.ui.console_pages.agentops_page import AgentOpsPage
from vision.ui.console_pages.mcp_page import McpConnectionsPage
from vision.ui.console_pages.multisearch_page import MultiSearchPage
from vision.ui.console_pages.overview_page import OverviewPage
from vision.ui.console_pages.research_page import ResearchHistoryPage
from vision.ui.console_pages.settings_page import HudSettingsPage
from vision.ui.console_pages.system_monitor_page import SystemMonitorPage
from vision.ui.console_pages.visualizations_page import VisualizationsPage

__all__ = [
    "AgentOpsPage",
    "HudSettingsPage",
    "McpConnectionsPage",
    "MultiSearchPage",
    "OverviewPage",
    "ResearchHistoryPage",
    "SystemMonitorPage",
    "VisualizationsPage",
]
