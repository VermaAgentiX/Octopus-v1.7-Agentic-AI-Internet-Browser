"""Redesigned workspace pages for Octopus Neural Command Center."""

from octopus.ui.console_pages.agentops_page import AgentOpsPage
from octopus.ui.console_pages.mcp_page import McpConnectionsPage
from octopus.ui.console_pages.multisearch_page import MultiSearchPage
from octopus.ui.console_pages.overview_page import OverviewPage
from octopus.ui.console_pages.research_page import ResearchHistoryPage
from octopus.ui.console_pages.settings_page import HudSettingsPage
from octopus.ui.console_pages.system_monitor_page import SystemMonitorPage
from octopus.ui.console_pages.visualizations_page import VisualizationsPage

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
