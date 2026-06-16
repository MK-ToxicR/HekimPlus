# Hekim+ Twilio SMS Kurulumu

Bu entegrasyon Twilio kimlik bilgilerini **asla frontend'e veya repository'ye koymaz**.
Canlı değerler yalnız `.env` / sunucu environment değişkenlerinde tutulmalıdır.

## 1. Gerekli environment değişkenleri

```env
TWILIO_ENABLED=True
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_FROM_NUMBER=+1xxxxxxxxxx
# Alternatif: Messaging Service kullanılıyorsa FROM yerine bunu doldurun.
TWILIO_MESSAGING_SERVICE_SID=
TWILIO_STATUS_CALLBACK_URL=
NOTIFICATION_CHANNELS=IN_APP,SMS
```

Türkiye alıcı numaraları `+905xxxxxxxxx` formatında olmalıdır. Backend `0530...`
ve `530...` biçimlerini otomatik E.164'e çevirir.

## 2. Risk uyarılarında SMS

`NOTIFICATION_CHANNELS=IN_APP,SMS` yapıldığında `HIGH` ve `MEDIUM` risk
bildirimlerinde doktora SMS gönderilir. Düşük risk ve sistem bilgisi SMS'e
düşmez; yalnız uygulama içi feed'de kalır.

## 3. Test endpoint

```http
POST /api/v1/notifications/sms/test/
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "phone": "+905xxxxxxxxx",
  "message": "Hekim+ test SMS bildirimi."
}
```

`TWILIO_ENABLED=False` iken canlı SMS gönderilmez; response `provider=twilio-disabled`
ile döner. Bu lokal demo ve test ortamını kırmamak içindir.

## 4. Güvenlik notu

Bir Auth Token yanlışlıkla commit edilirse Twilio Console'dan hemen rotate edin.
Eski token iptal edilmeden GitHub'dan silmek tek başına yeterli değildir.
