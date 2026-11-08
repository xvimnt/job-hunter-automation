"""
Base class and registry for external ATS automated appliers.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Tuple
from pathlib import Path
from playwright.async_api import Page

class BaseATSHandler(ABC):
    ats_name: str = "base"
    domains: list = []

    def __init__(self, candidate: Dict[str, Any], cv_path: Path):
        self.candidate = candidate
        self.cv_path = cv_path

    @abstractmethod
    async def can_handle(self, domain: str, url: str) -> bool:
        """Returns True if this handler supports the given domain or URL pattern."""
        pass

    @abstractmethod
    async def apply(self, page: Page, job: Dict[str, Any], cover_letter_text: str) -> Tuple[bool, str]:
        """Executes the automated application on the external ATS portal."""
        pass
