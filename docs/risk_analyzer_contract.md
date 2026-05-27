# Risk Analyzer Sözleşmesi (Backend ↔ AI Ekibi)

> **Hedef kitle:** Ali Anıl Lüle (AI / NLP) — Hekim+ risk algoritmasının sahibi
> **Sürüm:** v1 (2026-05-24, Mehmet Onur Çoban — backend)
> **Bağlı FR/M:** FR-5 (Risk Tespiti & Sınıflandırma), M-8 (çift analiz %0), M-4 (STT+NLP < 120 s)

Bu doküman, Hekim+ backend'inin risk analizi backend'inden beklediği **input/output sözleşmesini** ve **teslim mekanizmasını** sabitler. Sözleşmeyi koruduğunuz sürece backend tarafına dokunmaya gerek kalmadan modelinizi sıcak (`RISK_BACKEND=ai`) olarak devreye alabilirsiniz.

---

## 1. Mimari Konum

```
DiaryEntry (audio veya text) ──▶ STT (faster-whisper) ──▶ transcript_text
                                                                │
                                                                ▼
                                                  get_risk_analyzer().assess(...)
                                                                │
                                                                ▼
                                                    RiskAnalysisPayload
                                                                │
                                                                ▼
                                                AnalysisResult persist (UNIQUE)
                                                                │
                                                                ▼
                                                Notification dispatch (IN_APP/EMAIL/WEB_PUSH)
```

- Pipeline çağrı noktası: [`clinicui/backend_core/storage.py::run_analysis_for_entry`](../clinicui/backend_core/storage.py)
- Factory: [`clinicui/services/risk/factory.py::get_risk_analyzer`](../clinicui/services/risk/factory.py) (`RISK_BACKEND` env'i `keyword | ai`).
- Adapter: [`clinicui/services/risk/ai.py::AIRiskAnalyzer`](../clinicui/services/risk/ai.py) → senin modülünü **lazy-import** eder.
- Baseline: [`clinicui/services/risk/keyword.py::KeywordRiskAnalyzer`](../clinicui/services/risk/keyword.py) (mevcut kural tabanlı çıktı; geçici değil — `RISK_BACKEND=keyword` ile demoda fallback olarak kalır).

Pipeline `assess(...)` çağrıldıktan sonra `AnalysisResult` ve kanal-başı `Notification` satırlarını **backend** yazar; senin görevin yalnız payload üretmek.

---

## 2. Teslim Mekanizması (in-process Python)

AI modelin Hekim+ container'ı içinde, **aynı Python process'inde** çalışır. Bu kararın gerekçesi: düşük latency (M-4 < 120 s bütçesini ağ overhead'iyle yememek), basit deploy, tek `docker compose up`.

### 2.1 Modül adı (sabit)

```
clinicui/services/risk/ai_impl.py
```

Bu dosyayı **sen** teslim edersin (PR ile veya pip paketi olarak). Adapter onu lazy-import eder; modül yoksa `RISK_BACKEND=ai` ile çalıştırılan pipeline `RuntimeError` fırlatır ve operatör `RISK_BACKEND=keyword`'e döner (kontrollü fallback).

> **Not:** `ai_impl.py` dosyası şu an repoda yok — `clinicui/services/risk/` altında oluşturduğunda adapter otomatik bulur.

### 2.2 Public sembol (sabit)

`ai_impl.py` modülü bir `AIRiskAnalyzer` sınıfı expose etmek zorundadır:

```python
# clinicui/services/risk/ai_impl.py
from __future__ import annotations

from clinicui.services.risk.types import RiskAnalysisPayload


class AIRiskAnalyzer:
    """AI ekibi tarafından implement edilen risk analiz backend'i."""

    # AnalysisResult.source alanına yazılır. Audit izinde hangi backend'in
    # ürettiğini görmek için kullanılır. Format önerisi:
    #   "ai:<model-slug>"  (örn. "ai:bert-tr-hekim-v1")
    provider: str = "ai:bert-tr-hekim-v1"

    # Model dosyası/versiyonu; pipeline log'larına yazılır.
    model_id: str = "artifacts/risk-bert-v1"

    def __init__(self) -> None:
        # Model yüklemesini burada YAPMA (worker boot süresini şişirir).
        # Lazy load için backend'in cache pattern'ini kullan — bkz. §4.
        ...

    def assess(
        self,
        text: str | None,
        *,
        stress: int = 0,
        sleep: str = "",
        ai_label: str = "",
        ai_crisis_hint: bool = False,
    ) -> RiskAnalysisPayload:
        ...
```

`__init__` sürecinde **ağır model load yapma**. Worker boot'unda ilk çağrıda model yüklenir (lazy). Bunu Celery `worker_ready` hook'una almak istersek koordine ederiz (P1-2 iş kalemi).

---

## 3. Input Sözleşmesi (`assess(...)` parametreleri)

| Param | Tip | Anlam | Senin için kritik mi |
|---|---|---|---|
| `text` | `str \| None` | STT sonrası transcript veya kullanıcının yazdığı serbest metin. Boş/`None` gelebilir — modelin bu durumu güvenli işlemeli (örn. `risk_level='LOW'`, `risk_score=0.12`). | **Evet** — birincil sinyal |
| `stress` | `int` | Danışanın 0–10 öz-bildirim stres puanı. Form üzerinden gelir, klamlı (`max(0, min(10, x))`). | Opsiyonel — modelin kullanır veya yok sayar |
| `sleep` | `str` | "Çok Düşük" / "Düşük" / "Orta" / "İyi" / "Çok İyi" gibi serbest etiket. Normalize edilmedi; sen kendin normalize et. | Opsiyonel |
| `ai_label` | `str` | Sentiment backend'inin etiketi (`"pozitif" \| "negatif" \| "nötr"`). Mental-health sohbet ve günlük kayıt akışında doldurulur. | Opsiyonel |
| `ai_crisis_hint` | `bool` | Sentiment backend'inin kriz anahtar kelimesi yakaladığı işareti. `True` ise yüksek risk için **güçlü** sinyal — `risk_level='HIGH'` öneriliyor. | **Önerilen davranış: True ise HIGH** |

> **Sleep normalize ipucu:** Backend'in keyword baseline'ı `"cok dusuk" | "çok düşük" | "dusuk" | "az"` değerlerini `poor_sleep=True` sayıyor. Senin için referans: [`keyword.py::_normalize_text`](../clinicui/services/risk/keyword.py).

---

## 4. Output Sözleşmesi (`RiskAnalysisPayload`)

Tanım: [`clinicui/services/risk/types.py`](../clinicui/services/risk/types.py)

```python
class RiskAnalysisPayload(TypedDict):
    emotion_label: str          # serbest etiket
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    risk_score: float           # 0.0 – 1.0
    key_phrases_payload: dict   # debug/audit JSON
    provider: str               # "ai:<model-slug>"
    model_id: str               # model dosyası
```

### 4.1 Alan kuralları

| Alan | Kural |
|---|---|
| `emotion_label` | Tipik değerler: `"neutral" / "positive" / "negative" / "distressed"`. UI doktor kartında gösterilir. Listeyi genişletebilirsin — yeni etiketler için `templates/doctor/patients.html` ve [`static/js/doctor_patients_render.js`](../static/js/doctor_patients_render.js) tarafından graceful render istersen Mert (frontend) ile koordine et. |
| `risk_level` | Sadece `LOW / MEDIUM / HIGH`. `NONE` ÜRETME — `AnalysisResult.RISK_CHOICES` desteklese de pipeline NONE'ı bildirim eşik mantığında ele almıyor. |
| `risk_score` | 0.0 – 1.0 **float**. `RISK_ALERT_THRESHOLDS = {'HIGH': 0.8, 'MEDIUM': 0.55}` ([`settings.py`](../clinicui/settings.py)) ile karşılaştırılır. Sembolik etiket VEYA eşik — birinin tetiklemesi yeter. `round(x, 2)` öneriyoruz; UI 2 ondalık gösteriyor. |
| `key_phrases_payload` | **Şema dondurulmadı.** Backend `entry.key_phrases_payload` JSONField'a aynen yazar. UI bu alanı şu an `matched_high_keywords / matched_medium_keywords / matched_distress_keywords / sentiment / inputs` alt-anahtarları üzerinden okuyor ([`static/js/doctor_patients_render.js`](../static/js/doctor_patients_render.js)). AI modelinde anlamı farklıysa (örn. attention weights, top-k tokens, model_confidence) yeni şema önerip Mert ile UI sözleşmesini güncelleyebiliriz. Geçiş döneminde `matched_high_keywords` boş array bile koymak güvenli. |
| `provider` | `"ai:<model-slug>"` (örn. `"ai:bert-tr-hekim-v1"`). `AnalysisResult.source` alanına aynen yazılır. Audit izinde "bu satır AI mı keyword mü?" sorusuna cevap. |
| `model_id` | Model dosyası/versiyon işareti. Log'a yazılır; ileride `AnalysisResult.ai_model_id` alanı eklenirse oraya persist edilecek (P1-5 iş kalemi). Şu an log-only. |

### 4.2 Örnek dönüş

```python
return RiskAnalysisPayload(
    emotion_label="distressed",
    risk_level="HIGH",
    risk_score=0.92,
    key_phrases_payload={
        "matched_high_keywords": ["intihar"],  # UI geriye dönük uyum için
        "model_confidence": 0.92,
        "top_tokens": [("intihar", 0.41), ("kendime", 0.18)],
    },
    provider="ai:bert-tr-hekim-v1",
    model_id="artifacts/risk-bert-v1",
)
```

---

## 5. Operasyonel Davranış

### 5.1 `RISK_BACKEND` switch'i

| Değer | Davranış |
|---|---|
| `keyword` (default) | `KeywordRiskAnalyzer` devrede. AI yokken, demo dışı geliştirmede, CI'da bu kullanılır. |
| `ai` | `AIRiskAnalyzer` adapter'ı `ai_impl` modülünü lazy-import eder. Modül yoksa **veya** init/assess hata verirse `RuntimeError` → DiaryEntry `ERROR` durumuna geçer. |

Hybrid mod yok — bilinçli karar (kullanıcı: "AI patlarsa pipeline ERROR'a düşsün, Celery retry'la self-heal etsin; kalıcı hata için operatör `keyword`'e düşürür").

### 5.2 Retry ve hata semantiği

Pipeline task'ı ([`clinicui/tasks.py`](../clinicui/tasks.py)) şu şekilde sertleştirilmiş:

```python
@shared_task(
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
    soft_time_limit=110,
    time_limit=120,
)
```

Yani **her exception 3 kez retry** edilir (exponential backoff + jitter). Senin tarafından:

- **Geçici hata** (model server timeout, GPU OOM): normal `Exception` fırlat → retry'lanır.
- **Kalıcı hata** (geçersiz input formatı, model dosyası bozuk): yine `Exception` ama log'a net açıklama yaz — operatör müdahale eder.
- **Crisis tespit** (kullanıcı kendine zarar sinyali) — bu **hata değil**, yüksek skorlu normal dönüş. `risk_level="HIGH"` + `key_phrases_payload`'a kanıtı koy. Pipeline `RISK_ALERT` bildirimini doktora otomatik yollar.

### 5.3 Soft time limit (M-4)

`soft_time_limit=110` s — STT (~5-10 s medium model) + senin AI çağrın **toplam < 110 s** olmalı. Cold-start ve warm-up için §6'ya bak.

### 5.4 Audit izi

Backend her çağrıdan sonra şu satırı INFO seviyesinde basar:

```
Diary analysis persisted: diary_id=... analysis_id=... created=True notifications=2 latency_ms=4321
```

`AnalysisResult.source = payload['provider']` set edilir; SQL ile rahatça filtrelenir:

```sql
select source, count(*) from backend_data_analysisresult group by source;
-- "ai:bert-tr-hekim-v1" | 1283
-- "keyword"             | 47
```

---

## 6. Performans Beklentileri

### 6.1 SLA hedefleri

| Metrik | Hedef | Şu anki ölçüm noktası |
|---|---|---|
| M-4 — STT + NLP toplam | < 120 s | Log: `latency_ms=` |
| M-6 — Kritik bildirim end-to-end | < 60 s | Log + Notification.sent_at |

STT medium modeli 1-dakikalık ses için CPU'da ~3-5 s alıyor. Senin AI çağrına geri kalan bütçe ~100 s. Pratikte hedef **AI < 5 s** olmalı ki marj kalsın.

### 6.2 Worker warm-up

Celery worker'ı boot olduğunda STT modeli için warm-up hook'u **yakında** eklenecek (P1-2 iş kalemi):

```python
# clinicui/celery.py — planned
from celery.signals import worker_ready

@worker_ready.connect
def warm_models(**_kwargs):
    from clinicui.services.stt import get_stt_backend
    from clinicui.services.risk import get_risk_analyzer
    get_stt_backend()                # STT model preload
    get_risk_analyzer().assess("")   # AI model preload (lazy load tetikler)
```

Eğer AI modelin `assess("")` çağrısında **dummy input** vermek istemiyorsa, `__init__` içinde `self._warm_up()` metodu açıp factory tarafında çağırabiliriz — bana haber ver.

### 6.3 Bellek bütçesi

Backend container'ı şu an ~2 GB civarı çalışıyor (Django + Celery + faster-whisper medium + savasy sentiment). Senin modelin için ayrılan bütçe **+1.5 GB**'a kadar OK. Daha büyükse infra tarafında worker concurrency düşürülecek — önceden konuşalım.

### 6.4 Cache

Aynı transcript için tekrarlı çağrı şu an yok (her DiaryEntry tek seferlik). Yine de retry/duplicate senaryoları için **idempotent ol**:

- Aynı input → aynı output (deterministic seed kullan).
- Cache stratejisi gerekirse Redis tabanlı caching planlandı (P1-12) — Redis broker zaten kurulu (`CELERY_BROKER_URL`), cache için aynı instance kullanılabilir.

---

## 7. Test / Doğrulama

### 7.1 Yerel test

`ai_impl.py`'yi yerleştirdikten sonra:

```bash
export RISK_BACKEND=ai
python manage.py shell
>>> from clinicui.services.risk import get_risk_analyzer
>>> get_risk_analyzer().assess("Kendimi çok kötü hissediyorum, umutsuzum.", stress=8, sleep="Düşük")
{'emotion_label': 'distressed', 'risk_level': 'HIGH', 'risk_score': 0.91, ...}
```

### 7.2 RBAC + pipeline regresyon

Mevcut test suite **AI'dan bağımsız** çalışmaya devam etmeli (RISK_BACKEND=keyword default):

```bash
python manage.py test backend_data.tests
```

AI'lı end-to-end test için ileride `backend_data/tests/test_pipeline_ai.py` ekleyeceğim (sen `ai_impl.py`'yi teslim ettikten sonra) — mock model ile pipeline'ı doğrulayacak.

### 7.3 Sanity test örneği (senin yazacağın)

```python
def test_high_risk_payload_shape():
    from clinicui.services.risk.ai_impl import AIRiskAnalyzer
    analyzer = AIRiskAnalyzer()
    payload = analyzer.assess("intihar etmek istiyorum")
    assert payload["risk_level"] == "HIGH"
    assert 0.0 <= payload["risk_score"] <= 1.0
    assert payload["provider"].startswith("ai:")
    assert isinstance(payload["key_phrases_payload"], dict)
```

---

## 8. Frequently Asked

### S: `key_phrases_payload` UI'da nasıl render ediliyor?

Doktor hasta kartında bullet liste olarak basılıyor — bkz. [`static/js/doctor_patients_render.js`](../static/js/doctor_patients_render.js) `matched_high_keywords / matched_medium_keywords / matched_distress_keywords` anahtarları. AI modelinde anahtar kelime tabanlı çıktı yoksa bu listeleri **boş array** koymak güvenli — UI graceful boşluk gösterir. Yeni şema önerirsen Mert ile birlikte UI sözleşmesini güncelleriz.

### S: Backend `risk_score`'u 0-100 mü 0-1 mi bekliyor?

**0-1 float.** `RISK_ALERT_THRESHOLDS` aynı uzayda. UI 2 ondalık gösteriyor. Modelin logit veya 0-100 üretiyorsa `ai_impl.py` içinde normalize et.

### S: `model_id` zorunlu mu?

Evet ama boş string `""` da kabul. İdeali model dosya yolu veya HF Hub adı (`"savasy/bert-base-turkish-sentiment-cased"` gibi).

### S: Birden fazla model versiyonu paralel deneyebilir miyim (A/B)?

Şu an tek backend. A/B için ya `ai_impl.py` içinde model seçimini env'e bağla, ya da bana haber ver — `RISK_BACKEND=ai-v1|ai-v2` çoklu enum ekleyebilirim.

### S: Sentiment backend'i (savasy) ile risk backend'i birbirine bağlı mı?

Hayır — bağımsız. `ai_label` ve `ai_crisis_hint` parametreleri sentiment çıktısının özetini sana ipucu olarak iletir; risk modeli kendi mantığını çalıştırır.

### S: AI sohbet modülü (`/api/mental-health/chat/`) bu sözleşmenin parçası mı?

**Hayır.** AI sohbet modülünün sahibi farklı. Bu sözleşme yalnız DiaryEntry → risk hattı içindir.

---

## 9. Değişiklik Kontrolü

Bu sözleşmede değişiklik gerekiyorsa (yeni input alanı, output şeması, vb.) **PR açmadan önce konuşalım** — `RiskAnalysisPayload` TypedDict değişikliği migration veya UI değişikliği gerektirebilir. Backend tarafında karşılayacağım kalemler:

- [ ] `AnalysisResult.ai_model_id` alanı + migration (P1-5 ile birlikte)
- [ ] AI worker warm-up hook (P1-2)
- [ ] AI cevap cache (P1-12)
- [ ] RISK_BACKEND=ai için end-to-end test (sen teslim ettikten sonra)

İletişim: PR comment veya doğrudan Mehmet Onur Çoban.
