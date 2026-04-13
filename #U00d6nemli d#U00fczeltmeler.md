# Klinik UI Demo (Frontend-Only)

Bu paket, demo amacli UI ekranlarini icerir:
- Danisan: Gunluk ses kaydi (demo state) + dosya yukleme progress
- Danisan: Sohbet (Messenger+WhatsApp hissi) + premium klinik side panel
- Doktor: Danisan ozet mini kartlari (risk / trend / hizli aksiyon)

## Tema
- Mavi/Beyaz kurumsal
- Lacivert vurgu
- Acik turkuaz gecis ve highlight
- Bootstrap 5 + ozel theme.css / chat.css

## AI maskeleme (payload)
UI'da isimler gorunebilir.
AI request'inde ham isim/soyisim gondermeyin:
- patient_id (UUID veya P-xxx)
- mask_name: "P-102" gibi
- text / transcript

python -m venv venv
venv\Scripts\activate

python manage.py runserver
