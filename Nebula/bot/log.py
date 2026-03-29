"""
log.py — Nebula by Server Builders
Colourised console logging helpers.
"""

from __future__ import annotations

import datetime
from colorama import Fore, Style, init

init(autoreset=True)


def _timestamp() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


async def log_success(title: str, detail: str = "") -> None:
    """Green — operation completed successfully."""
    print(f"{Fore.GREEN}[✓ SUCCESS] [{_timestamp()}] {title}{Style.RESET_ALL}"
          + (f"\n           {Fore.GREEN}{detail}" if detail else ""))


async def log_info(title: str, detail: str = "") -> None:
    """Cyan — general informational message."""
    print(f"{Fore.CYAN}[ℹ INFO]    [{_timestamp()}] {title}{Style.RESET_ALL}"
          + (f"\n           {Fore.CYAN}{detail}" if detail else ""))


async def log_warning(title: str, detail: str = "") -> None:
    """Yellow — non-fatal warning."""
    print(f"{Fore.YELLOW}[⚠ WARNING] [{_timestamp()}] {title}{Style.RESET_ALL}"
          + (f"\n           {Fore.YELLOW}{detail}" if detail else ""))


async def log_error(title: str, detail: str = "") -> None:
    """Red — error or exception."""
    print(f"{Fore.RED}[✗ ERROR]   [{_timestamp()}] {title}{Style.RESET_ALL}"
          + (f"\n           {Fore.RED}{detail}" if detail else ""))
