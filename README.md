# Talabalar topshiriqlarini avtomatik tekshirish va ballash tizimi

Minimalistik **Liquid Glass (Glassmorphism)** dizayn uslubida yaratilgan, 4 ta o‘quv guruhi (`BAN-N902U`, `BAN-N901U`, `BMA-N901U`, `ACC-N901U`), 52 nafar talaba va **Admin / Talaba** rollarini qo‘llab-quvvatlovchi avtomatik topshiriq tekshirish, plagiat aniqlash va ballash platformasi.

## Asosiy imkoniyatlar
- **Rollar va Kirish:**
  - **Admin:** `admin` / `12345` (`bcrypt` + JWT)
  - **Talaba:** Shaxsiy `login` va `parol` orqali kiradi — tizim uning to‘liq F.I.Sh. va guruhini avtomatik taniydi (barcha login-parollar `talabalar_login_parol.xlsx` faylida hamda Admin panelida mavjud).
- **18 ta real topshiriq (har bir guruhga):**
  - Word (`.docx`), Excel (`.xlsx`), Google Forms, Microsoft Access (`.accdb`/`.mdb`), PowerPoint (`.pptx`), Canva taqdimot va vizitkalar.
  - Barcha topshiriqlarda asosiy formatdan tashqari **`.jpg`, `.jpeg`, `.png`, `.webp` va `.pdf`** skrinshot/rasmlarni ham yuklash qo‘llab-quvvatlanadi.
- **Avtomatik tekshirish dvigateli:**
  - Word matn/jadval/shakl tekshiruvi, Excel qiymat va formula (`SUM`, `AVERAGE`) tekshiruvi, PowerPoint slaydlar soni tekshiruvi, Access/PDF/rasm haqiqiyligi hamda bo‘sh/bir xil rangli rasmni rad etish.
- **Anti-Plagiat (Bir xil rasm va fayllarni aniqlash):**
  - SHA-256 (aynan bir xil fayl), Perceptual Image Hash — dHash (kichraytirilgan/qayta siqilgan bir xil rasmlar) va hujjat tarkibi xeshi orqali ikki talabaning bir xil javobini aniqlaydi va **Admin → Ogohlantirishlar** bo‘limiga darhol bildirishnoma yuboradi.

## Texnologiyalar
- **Backend:** Python 3, FastAPI, SQLAlchemy (SQLite), bcrypt, PyJWT, openpyxl, python-docx, python-pptx, Pillow
- **Frontend:** React 18, Vite, Tailwind CSS v4, Lucide Icons

## Ishga tushirish

### 1. Backend (FastAPI — port `8000`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite — port `5173`)
```powershell
cd frontend
npm install
npm run dev
```

Brauzerda oching: **http://localhost:5173**

## Testlarni ishga tushirish
```powershell
cd backend
.\.venv\Scripts\python -m pytest -v
```
