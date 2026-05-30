"""Risk analizi servis paketi (FR-5, M-8).

AI ekibi (Ali Anıl) gerçek modeli takmadan pipeline'ı bekletmemek için
hot-swap edilebilir bir factory ile çalışır. Sözleşme dokümanı:
`docs/risk_analyzer_contract.md`.

Public yüzey: `get_risk_analyzer` ve `RiskAnalysisPayload`.
"""
from .factory import get_risk_analyzer
from .types import RiskAnalysisPayload

__all__ = ["RiskAnalysisPayload", "get_risk_analyzer"]
