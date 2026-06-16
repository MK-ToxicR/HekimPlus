# Hekim+ Twilio WhatsApp Doğrulama Kurulumu

Bu sürümde login doğrulama kanalı varsayılan olarak WhatsApp yapılmıştır.
SMS risk bildirimi altyapısı korunur; yalnızca giriş OTP akışı WhatsApp ile gönderilir.

## .env ayarları

```env
TWILIO_VERIFICATION_CHANNEL=WHATSAPP
TWILIO_WHATSAPP_ENABLED=True
TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
```

`TWILIO_WHATSAPP_FROM` değeri Twilio WhatsApp Sandbox için varsayılan numaradır.
Production WhatsApp Business sender kullanıyorsanız kendi onaylı WhatsApp sender
değerinizi `whatsapp:+...` formatında yazın.

## Sandbox kullanımı

Twilio Console > Messaging > Try it out > Send a WhatsApp message sayfasından
verilen `join ...` kodunu kendi WhatsApp hesabınızdan sandbox numarasına gönderin.
Sandbox'a katılmamış numaralara WhatsApp mesajı gitmez.

## Test

```powershell
docker compose down
docker compose up --build --force-recreate
```

Yeni terminalde:

```powershell
docker compose exec web printenv TWILIO_VERIFICATION_CHANNEL
docker compose exec web printenv TWILIO_WHATSAPP_ENABLED
docker compose exec web printenv TWILIO_WHATSAPP_FROM
```

Django shell ile doğrudan test:

```python
from clinicui.services.notify.whatsapp import send_whatsapp
send_whatsapp("+905XXXXXXXXX", "Hekim+ WhatsApp test")
```

Başarılı sonuçta `provider='twilio-whatsapp'` ve `message_sid='SM...'` görünür.
