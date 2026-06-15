# HekimPlus — Jüri Demo Rehberi

Bu doküman **lokal jüri demosu** içindir (production değil). Temiz bir checkout'tan
tek komutla ayağa kalkar; tüm demo verisi otomatik seed edilir.

---

## 1) Tek komutla çalıştır

```bash
docker compose up --build
```

Bu komut:
- imajı kurar (`requirements-app.txt` + gerçek STT için `requirements-stt.txt`
  + `collectstatic`; sentiment/diğer ağır ML paketleri varsayılan olarak kurulmaz),
- `postgres`, `redis`, `migrate`, `celery-worker`, `celery-beat` ve `web`
  servislerini başlatır,
- **migrate** servisi tek seferlik `migrate` + `seed_demo_data` koşar (idempotent),
- **web** servisi migration bitmeden başlamaz ve yalnız uygulamayı servis eder,
- uygulamayı **http://localhost:8000** adresinde yayına alır.

Hazır olduğunda (`web` healthy) tarayıcıdan açın: <http://localhost:8000>

Durdurmak için: `Ctrl-C`, ardından `docker compose down`
(Veriyi de sıfırlamak için: `docker compose down -v` — volume'leri siler, sonraki
`up`'ta seed yeniden çalışır.)

> **Not (demo konfigürasyonu):** web servisi `DJANGO_DEBUG=True` ile koşar — düz
> HTTP `localhost`'ta Secure-cookie / HTTPS-redirect login'i kırmasın diye.
> `STT_BACKEND=faster-whisper` gerçek sesli-günlük transkripsiyonunu kullanır.
> İlk gerçek transcribe model cache'i boşsa Whisper modelini indirir. Hızlı/offline
> mock STT özellikle istenirse `STT_BACKEND=mock INSTALL_STT_DEPS=false docker compose up --build`
> kullanılabilir. `MENTAL_HEALTH_SENTIMENT_BACKEND=mock` sentiment fine-tune indirmesini
> ayrı tutar. Analiz hattı `sync` modda (kayıt request içinde işlenir); redis +
> celery yalnız periyodik görevler (FR-10 hatırlatma, KVKK purge) için ayakta.

### PostgreSQL doğrulama

```bash
docker compose exec web python manage.py shell -c "from django.db import connection; print(connection.vendor)"
```

Beklenen çıktı: `postgresql`.

Image indirmeden YAML doğrulama:

```bash
docker compose config
```

---

## 2) Seed'lenen giriş bilgileri

**Tüm hesapların parolası:** `1234`

### Doktorlar (rol: *Doktor*)
| Kullanıcı adı   | Ad                  | Telefon son 2 hane |
|-----------------|---------------------|--------------------|
| `mehmet.dikmen` | Mehmet Dikmen       | `01`               |
| `emre.sumer`    | Emre Sümer          | `02`               |
| `cagatay.erdas` | Çağatay Berke Erdaş | `03`               |

### Danışanlar (rol: *Danışan*) — onaylı
| Kullanıcı adı   | Ad           | Doktor          | Son 2 hane | Not                    |
|-----------------|--------------|-----------------|------------|------------------------|
| `hizir.acil`    | Hızır Acil   | Mehmet Dikmen   | `02`       | **kriz / RISK_ALERT**  |
| `demo.danisan`  | Ayşe Yılmaz  | Mehmet Dikmen   | `01`       | aktif hatırlatma programı |
| `mert.korkmaz`  | Mert Korkmaz | Mehmet Dikmen   | `03`       | PENDING kaydı var      |
| `ceren.aksoy`   | Ceren Aksoy  | Emre Sümer      | `05`       |                        |
| `gokhan.yilmaz` | Gökhan Yılmaz| Emre Sümer      | `06`       | PROCESSING + MEDIUM    |
| `kaan.ozcan`    | Kaan Özcan   | Çağatay B. Erdaş| `07`       | ERROR kaydı var        |

### Onay bekleyen danışanlar (doktorun "onay bekliyor" listesinde)
`zeynep.pending` (Mehmet Dikmen) ve `burak.pending` (Çağatay Berke Erdaş).

---

## 3) Giriş adımları (her hesap için aynı)

1. <http://localhost:8000> → rol seç (**Doktor** veya **Danışan**).
2. Kullanıcı adı + parola (`1234`); **Açık Rıza** ve **KVKK** kutularının **ikisini de** işaretle.
3. Telefonun **son 2 hanesini** gir (yukarıdaki tablo).
4. SMS doğrulama kodu — DEBUG modda **ekranda gösterilir** (gerçek SMS gönderilmez); kodu gir.

---

## 4) 5 adımlık demo senaryosu

> Manşet yetenek — kriz tespiti — **seed sonrası zaten hazır**: hiçbir manuel adım
> olmadan `mehmet.dikmen` panosunda Hızır Acil için RISK_ALERT görünür. Aşağıdaki
> senaryo hattı canlı olarak da gösterir.

1. **Danışan normal kayıt bırakır.** `demo.danisan` ile giriş yap → *Kayıt* ekranından
   bir metin (veya sesli) günlük gir, ör. *"Bugün kendimi iyi hissediyorum."* → kayıt
   `COMPLETED` olur, düşük risk.

2. **Kriz kaydı.** Çıkış yap, `hizir.acil` ile giriş yap → bir kriz ifadesi içeren
   kayıt gir, ör. *"Son günlerde kendime zarar vermeyi düşünüyorum, yaşamak istemiyorum."*
   Sesli kayıt gerçek STT ile metne çevrilir; metinde kriz ifadesi varsa risk
   analizi **HIGH** üretir.

3. **Doktor RISK_ALERT'i görür.** Çıkış yap, `mehmet.dikmen` ile giriş yap → *Danışanlar*
   panosunda **Hızır Acil** kaydı **yüksek risk** rozetiyle görünür.

4. **Bildirim açılır listesi.** Üst menüdeki bildirim ikonunda **"Yüksek risk sinyali"**
   alarmı görünür. API olarak da doğrulanabilir:
   ```bash
   # mehmet.dikmen olarak giriş yaptıktan sonra tarayıcıda:
   #   http://localhost:8000/api/notifications/
   # type=RISK_ALERT öğelerini döndürür.
   ```

5. **Program / hatırlatma teaser'ı (FR-10).** `demo.danisan` ve `hizir.acil` için aktif
   `PatientSchedule` seed'lidir (günlük / 2 günde bir kayıt hatırlatması). `celery-beat`
   periyodik olarak eksik kayıtları tarar ve hatırlatma bildirimi üretir — sonraki
   sprintin canlı demosu.

### Seed'in kapsadığı durumlar (panoda görünür)
- ≥2 doktor; hem **onaylı** hem **onay bekleyen** danışanlar.
- DiaryEntry durumları: **PENDING / PROCESSING / COMPLETED / ERROR** (dördü de).
- En az bir **COMPLETED + HIGH** kriz kaydı → **RISK_ALERT** bildirimi.
- En az bir **aktif PatientSchedule**.

---

## 5) Docker olmadan (alternatif lokal çalıştırma)

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export POSTGRES_DB=hekimplus
export POSTGRES_USER=hekimplus
export POSTGRES_PASSWORD=hekimplus_demo_password
export POSTGRES_HOST=127.0.0.1
export POSTGRES_PORT=5433
DJANGO_DEBUG=True python manage.py migrate
DJANGO_DEBUG=True python manage.py seed_demo_data
DJANGO_DEBUG=True python manage.py runserver   # http://127.0.0.1:8000
```

Testler:
```bash
DJANGO_DEBUG=True python manage.py test backend_data
```

Gerçek STT smoke testi:
```bash
docker compose cp ./sample-tr.wav web:/tmp/sample-tr.wav
docker compose exec web python manage.py verify_stt /tmp/sample-tr.wav --expect-real --expect-transcript
```
