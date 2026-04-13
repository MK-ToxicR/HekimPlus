from __future__ import annotations

from typing import Protocol

from .types import SentimentResult


class SentimentAnalyzer(Protocol):
    """Gerçek model (ör. akoksal/bounti) ve mock aynı arayüzü uygular."""

    def analyze(self, text: str) -> SentimentResult: ...
