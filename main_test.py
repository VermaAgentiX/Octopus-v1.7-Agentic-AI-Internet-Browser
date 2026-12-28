# This Python file uses the following encoding: utf-8
"""Responsive Intro UI entry point for Octopus Agentic Visual Intelligence Platform."""

from __future__ import annotations

import sys

from octopus.app import run_app


def main() -> int:
    return run_app(ui_mode="nexus", argv=sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
