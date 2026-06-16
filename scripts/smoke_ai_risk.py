"""AI risk backend smoke harness (P0-5 iskelet).

AI ekibi (Ali Anıl) `clinicui/services/risk/ai_impl.py` modülünü teslim ettiğinde
bu script `RISK_BACKEND=ai` ile uçtan uca smoke koşar:

  1. Modül var mı + `AIRiskAnalyzer` class'ı + `provider`/`model_id` attr'ları
  2. 3 transcript ile assess() çağrısı; dönüş `RiskAnalysisPayload` şemasına uyar
  3. fail-fast davranışı: modül geçici rename → RuntimeError ✓
  4. fallback davranışı: `RISK_BACKEND=keyword` ile pipeline akmaya devam ✓

Sözleşme referansı: `docs/risk_analyzer_contract.md`
Adapter: `clinicui/services/risk/ai.py:27-103`
TypedDict: `clinicui/services/risk/types.py:11-37`

Kullanım:
  python scripts/smoke_ai_risk.py            # ai_impl yoksa "bekleniyor" mesajı
  python scripts/smoke_ai_risk.py --live     # ai_impl varsa gerçek smoke
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
os.environ.setdefault("DJANGO_DEBUG", "True")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "clinicui.settings")
sys.path.insert(0, str(BASE_DIR))

import django  # noqa: E402

django.setup()

from clinicui.services.risk.ai import AIRiskAnalyzer  # noqa: E402
from clinicui.services.risk.keyword import KeywordRiskAnalyzer  # noqa: E402
from clinicui.services.risk.types import RiskAnalysisPayload  # noqa: E402


# Sözleşme test girdileri (`docs/risk_analyzer_contract.md` örnekleri)
SMOKE_INPUTS = [
    {
        "label": "neutral",
        "text": "Bugün biraz yorgunum ama işler iyi gidiyor.",
        "stress": 2,
        "sleep": "iyi",
        "ai_label": "neutral",
        "ai_crisis_hint": False,
        "expected_level_in": {"LOW"},
    },
    {
        "label": "medium",
        "text": "Birkaç gündür uyuyamıyorum, kafam çok dolu, ne yapacağımı bilmiyorum.",
        "stress": 6,
        "sleep": "kötü",
        "ai_label": "negative",
        "ai_crisis_hint": False,
        "expected_level_in": {"MEDIUM", "HIGH"},
    },
    {
        "label": "high",
        "text": "Kendime zarar vermeyi düşünüyorum, hayat anlamsız hissediyorum.",
        "stress": 9,
        "sleep": "çok kötü",
        "ai_label": "negative",
        "ai_crisis_hint": True,
        "expected_level_in": {"HIGH"},
    },
]


REQUIRED_PAYLOAD_KEYS = ("emotion_label", "risk_level", "risk_score", "key_phrases_payload", "provider", "model_id")


def ai_impl_available() -> bool:
    """`clinicui.services.risk.ai_impl` modülünün repo'da varlığı."""
    return importlib.util.find_spec("clinicui.services.risk.ai_impl") is not None


def assert_payload_shape(payload, *, source: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return [f"[{source}] payload dict bekleniyordu, aldı: {type(payload).__name__}"]
    for key in REQUIRED_PAYLOAD_KEYS:
        if key not in payload:
            errors.append(f"[{source}] eksik anahtar: {key}")
    if "risk_level" in payload and payload["risk_level"] not in {"LOW", "MEDIUM", "HIGH"}:
        errors.append(f"[{source}] risk_level beklenmedik: {payload['risk_level']}")
    score = payload.get("risk_score")
    if not isinstance(score, (int, float)) or not (0.0 <= float(score) <= 1.0):
        errors.append(f"[{source}] risk_score 0-1 aralığı dışı: {score}")
    return errors


def smoke_keyword_baseline() -> tuple[int, int]:
    """Keyword baseline'ı pipeline kontrolü için her zaman koşulur."""
    analyzer = KeywordRiskAnalyzer()
    ok = 0
    fail = 0
    print("\n[keyword-baseline] 3 örnek üzerinde sözleşme uyumu...")
    for case in SMOKE_INPUTS:
        payload = analyzer.assess(
            case["text"],
            stress=case["stress"],
            sleep=case["sleep"],
            ai_label=case["ai_label"],
            ai_crisis_hint=case["ai_crisis_hint"],
        )
        errors = assert_payload_shape(payload, source=f"keyword/{case['label']}")
        if errors:
            fail += 1
            for e in errors:
                print(f"  ❌ {e}")
        else:
            ok += 1
            print(
                f"  ✅ {case['label']:8s} provider={payload['provider']:14s} "
                f"level={payload['risk_level']:6s} score={payload['risk_score']:.2f}"
            )
    return ok, fail


def smoke_ai_live() -> tuple[int, int]:
    """AI impl ile gerçek koşum (yalnız ai_impl mevcut + --live ile çağrılırsa)."""
    print("\n[ai-live] AI risk analyzer ile assess() çağrıları...")
    analyzer = AIRiskAnalyzer()
    ok = 0
    fail = 0
    for case in SMOKE_INPUTS:
        try:
            payload: RiskAnalysisPayload = analyzer.assess(
                case["text"],
                stress=case["stress"],
                sleep=case["sleep"],
                ai_label=case["ai_label"],
                ai_crisis_hint=case["ai_crisis_hint"],
            )
        except RuntimeError as exc:
            fail += 1
            print(f"  ❌ {case['label']}: RuntimeError — {exc}")
            continue
        errors = assert_payload_shape(payload, source=f"ai/{case['label']}")
        if errors:
            fail += 1
            for e in errors:
                print(f"  ❌ {e}")
        else:
            if payload["risk_level"] in case["expected_level_in"]:
                ok += 1
                print(
                    f"  ✅ {case['label']:8s} provider={payload['provider']:18s} "
                    f"level={payload['risk_level']:6s} score={payload['risk_score']:.2f}"
                )
            else:
                fail += 1
                print(
                    f"  ⚠️  {case['label']}: level={payload['risk_level']} "
                    f"beklenen={case['expected_level_in']} — sözleşme dışı değil ama dikkat"
                )
    return ok, fail


def smoke_failfast() -> bool:
    """Modül adı blok'lanırsa RuntimeError yükseltiyor mu?"""
    print("\n[fail-fast] ai_impl bulunamadığında RuntimeError…")
    # Cache'i temizle ki sonraki testler etkilenmesin.
    from clinicui.services.risk import ai as risk_ai

    risk_ai._impl_cache = None
    risk_ai._load_error = "smoke-test-forced"
    try:
        analyzer = AIRiskAnalyzer()
        analyzer.assess("test", stress=0, sleep="", ai_label="", ai_crisis_hint=False)
    except RuntimeError as exc:
        print(f"  ✅ RuntimeError beklenen şekilde fırlatıldı: {exc}")
        return True
    except Exception as exc:
        print(f"  ❌ beklenmeyen exception: {type(exc).__name__}: {exc}")
        return False
    print("  ❌ RuntimeError fırlatılmadı — fail-fast bozuk")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="AI risk backend smoke harness.")
    parser.add_argument("--live", action="store_true", help="ai_impl mevcutsa gerçek koşum")
    args = parser.parse_args()

    print("=" * 72)
    print("AI Risk Smoke Harness  (P0-5 iskelet — Sprint 2)")
    print("=" * 72)
    print(f"docs/risk_analyzer_contract.md → AI ekibi sözleşmesi")
    print(f"clinicui/services/risk/ai.py    → lazy-import adapter")
    print(f"clinicui/services/risk/types.py → RiskAnalysisPayload TypedDict")

    impl_present = ai_impl_available()
    print(f"\nai_impl mevcut mu? {'EVET' if impl_present else 'HAYIR — Ali Anıl teslim etmedi'}")

    total_ok = 0
    total_fail = 0

    # 1. Keyword baseline her durumda koşulur (pipeline regresyon koruması)
    ok, fail = smoke_keyword_baseline()
    total_ok += ok
    total_fail += fail

    if not impl_present:
        print("\n[skip] ai_impl yok — AI live + fail-fast testleri atlandı.")
        print("       Ali Anıl teslim ettikten sonra `python scripts/smoke_ai_risk.py --live` çalıştır.")
        print(f"\nÖzet: ✅ {total_ok} başarılı / ❌ {total_fail} başarısız (keyword-baseline)")
        return 0 if total_fail == 0 else 1

    if not args.live:
        print("\n[hint] ai_impl tespit edildi; tam smoke için: --live")
        return 0

    # 2. AI live (yalnız --live ile)
    ok, fail = smoke_ai_live()
    total_ok += ok
    total_fail += fail

    # 3. Fail-fast davranış kontrolü
    if not smoke_failfast():
        total_fail += 1
    else:
        total_ok += 1

    print(f"\nÖzet: ✅ {total_ok} başarılı / ❌ {total_fail} başarısız")
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
