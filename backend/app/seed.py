import json
import re
from sqlalchemy.orm import Session
from .models import Admin, Group, Student, Assignment
from .auth import hash_password
from .scoring import normalize_name


GROUPS_DATA = [
    ("BAN-N902U", "BAN-N902U"),
    ("BAN-N901U", "BAN-N901U"),
    ("BMA-N901U", "BMA-N901U"),
    ("ACC-N901U", "ACC-N901U"),
]

# Real student rosters transcribed from images 2, 3, 4
ROSTERS = {
    "BAN-N902U": [
        "ABDUKARIMOVA SARVINOZ ABDUXALIM QIZI",
        "ABDULLOJONOVA O'KTAMOY OTAXO'JA QIZI",
        "AHMADJONOV SHEROZBEK AKBARXON O'G'LI",
        "ALIYEV BOBURSHOH AZAMJON O'G'LI",
        "G'OFIRJONOV AZIZBEK RUSTAMJON O'G'LI",
        "LOCHINBAYEVA SHAHZODA FARHODJON QIZI",
        "MIRZAYEVA NILUFAR MUZAFFAR QIZI",
        "MUTAYEVA SUGDIYONA ULUGBEK QIZI",
        "NOSIROVA MAFTUNABONU NODIRJON QIZI",
        "OLIMJONOV MIRJAXON MIRZAODIL O'G'LI",
        "ORTIQMAMATOVA SHODIYONA DILSHOD QIZI",
        "QO'CHQORALIYEV XAYITBEK DONYOR O'G'LI",
        "QULDOSHALIYEV SARVARBEK FARXODJON O'G'LI",
        "RAHMONALIYEV JAHONGIR JO'RABEK O'G'LI",
        "SAMIYEVA DURDONA SALIMJON QIZI",
        "SAYFIDDINOVA ODINA NARIMON QIZI",
        "SOTIVOLDIYEV YUNUSALI SHOKIRJON O'G'LI",
        "TURSUNOVA RUXSHONA ZAFAR QIZI",
        "UMATOV ULUG'BEK ASHURALI O'G'LI",
        "USMANOVA DILNURA ABDUKARIM QIZI",
        "USMONJONOV ZOKIRJON A'ZAMJON O'G'LI",
        "XUDOYBERDIYEV BEXRUZ BAHROMJON O'G'LI",
        "YUNUSJONOVA ZARRINA MAXSUDJON QIZI",
    ],
    "BMA-N901U": [
        "ABDULBOQIYEV ABDULLOH YODGORJON O'G'LI",
        "ADUFATTOYEVA OMINAXON AVAZBEK QIZI",
        "AHMATOVA MADINABONU HOJAKBAR QIZI",
        "AMINJONOV ANVARJON ABRORJON O'G'LI",
        "BOSITOV YUNUSXON BAXODIR O'G'LI",
        "ERKINALIYEVA ZIYODA SHUXRATJON QIZI",
        "FAZLIDDINOV FIRDAVS MUZAFFAR O'G'LI",
        "HABIBULLAYEVA MOHINAXON SHERZOD QIZI",
        "IKROMJONOV IBROXIMJON ALIJON O'G'LI",
        "JO'RAYEVA BONU JAMOL QIZI",
        "MAXMUDOVA XUSNIDAXON AXAD QIZI",
        "ORIBJONOVA ZULFIZAR NOZIMJON QIZI",
        "QOSIMOV BEKZOD SHUXRATJON O'G'LI",
        "TURDIBOYEVA RUXSHONABONU FURQAT QIZI",
    ],
    "ACC-N901U": [
        "ALIJONOVA SHODIYONA BAXTIYOR QIZI",
        "AXMADJONOV XOJIAKBAR SHOKIRJON O'G'LI",
        "BOLTIBOYEVA MEHRUBON AZAMJON QIZI",
        "MAMUTJONOV ASADBEK GULOMJON O'G'LI",
        "NASRIDDINOV JAVLONBEK XABIBULLO O'G'LI",
        "NODIRJONOV OZODBEK NODIRJONOV O'G'LI",
        "NORMATOV MUSTAFO G'AYRATJON O'G'LI",
        "ORTIG'ALIYEV AZIZBEK BOXODIRJON O'G'LI",
        "RAHIMOVA O'G'ILOY MUHAMMADJON QIZI",
        "SAGITOVA SAFINA FANISOVNA",
        "TURSUNOV ODILBEK SANJARBEK O'G'LI",
        "YO'LDASHXONOV MUXRIDDIN MAMIRXO'JA O'G'LI",
        "YUNUSOV NURULLOH ABDUSAMAD O'G'LI",
        "ZAYNITDINOV SAYIDMUXAMMAD FAZLIDDIN O'G'LI",
        "ZOKIRJONOV ASADBEK RUSTAM O'G'LI",
    ],
}

PASSWORD_PREFIX = {
    "BAN-N902U": "ban902",
    "BAN-N901U": "ban901",
    "BMA-N901U": "bma901",
    "ACC-N901U": "acc901",
}


def _slugify_part(text: str) -> str:
    """Convert Uzbek/Latin name part to clean lowercase ASCII login fragment."""
    s = text.lower().replace("'", "").replace("’", "").replace("`", "")
    s = re.sub(r"[^a-z0-9]+", "", s)
    return s


def _title_uz(word: str) -> str:
    if not word:
        return ""
    low = word.lower()
    if low in ("qizi", "o'g'li"):
        return low
    # Title-case respecting apostrophes (e.g. O'ktamoy, G'ofirjonov)
    return low[0].upper() + low[1:]


def _format_full_name(raw: str) -> tuple[str, str, str]:
    """
    Returns (first_name, last_name, full_name_display) from 'FAMILIYA ISM OTASINING_ISMI ...'
    """
    parts = raw.strip().split()
    formatted = [_title_uz(p) for p in parts]
    last_name = formatted[0] if len(formatted) >= 1 else ""
    first_name = formatted[1] if len(formatted) >= 2 else ""
    full_name = " ".join(formatted)
    return first_name, last_name, full_name


def seed_initial_data(db: Session) -> None:
    # 1. Seed default Admin (admin / 12345)
    admin = db.query(Admin).filter(Admin.username == "admin").first()
    if not admin:
        admin = Admin(username="admin", password_hash=hash_password("12345"))
        db.add(admin)

    # 2. Seed Groups
    group_map = {}
    for code, name in GROUPS_DATA:
        grp = db.query(Group).filter(Group.code == code).first()
        if not grp:
            grp = Group(code=code, name=name)
            db.add(grp)
            db.flush()
        group_map[code] = grp

    db.commit()

    # 3. Seed Students with unique login & password
    used_usernames = {row[0] for row in db.query(Student.username).all()}

    for group_code, names in ROSTERS.items():
        grp = group_map[group_code]
        pw_prefix = PASSWORD_PREFIX.get(group_code, "std")

        for idx, raw_full in enumerate(names, start=1):
            first_name, last_name, full_name = _format_full_name(raw_full)
            norm_first = normalize_name(first_name)
            norm_last = normalize_name(last_name)

            existing = (
                db.query(Student)
                .filter(
                    Student.normalized_first_name == norm_first,
                    Student.normalized_last_name == norm_last,
                    Student.group_id == grp.id,
                )
                .first()
            )
            if existing:
                continue

            base_username = f"{_slugify_part(last_name)}.{_slugify_part(first_name)}"
            username = base_username
            suffix = 2
            while username in used_usernames:
                username = f"{base_username}{suffix}"
                suffix += 1
            used_usernames.add(username)

            plain_pw = f"{pw_prefix}{idx:02d}"

            student = Student(
                first_name=first_name,
                last_name=last_name,
                full_name=full_name,
                username=username,
                password_hash=hash_password(plain_pw),
                initial_password=plain_pw,
                normalized_first_name=norm_first,
                normalized_last_name=norm_last,
                group_id=grp.id,
                total_score=0,
            )
            db.add(student)

    db.commit()

    # 4. Seed all 18 real assignments per group if none exist yet
    if db.query(Assignment).count() == 0:
        real_assignments = [
            # --- WORD (1-3) ---
            {
                "title": "1-topshiriq (Word): Boshlang‘ich va matn formatlash (50 ta mashq)",
                "description": (
                    "Microsoft Word dasturida boshlang‘ich amaliy mashqlarni bajaring: "
                    "«Men Microsoft Word dasturini o‘rganmoqdaman» jumlasini yozish, shrift/rang/tekislash, "
                    "ro‘yxatlar va «Mening kun tartibim» sarlavhasini yaratish. Tayyor .docx faylni yuklang."
                ),
                "allowed_extensions": ".docx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {
                    "docx_blocks": [
                        "Microsoft Word",
                        "Mening kun tartibim",
                    ],
                    "min_blocks_match": 1,
                },
            },
            {
                "title": "2-topshiriq (Word): Shakllar, ramkalar, jadvallar va IT afzalliklari",
                "description": (
                    "Word hujjatida 4 ta bo‘limni bajaring: 1) Shakllar (Bosh sahifa, Bizning maqsadimiz, Sifat, Bilim, Oila, Kelajak); "
                    "2) 4 xil ramkadagi hikmatlar; 3) «Talabalar ro‘yxati» jadvali (Ali Valiyev, Sardor Raximov, Madina Karimova, "
                    "Jahongir Qodirov, Ziyodulla Abdullayev); 4) «IT sohasining afzalliklari» 5 bandli ro‘yxati."
                ),
                "allowed_extensions": ".docx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {
                    "docx_blocks": [
                        "Talabalar ro",
                        "Ali Valiyev",
                        "Madina Karimova",
                        "IT sohasining afzalliklari",
                    ],
                    "min_blocks_match": 3,
                },
            },
            {
                "title": "3-topshiriq (Word): «Axborot texnologiyalari» 2 sahifali hisobot",
                "description": (
                    "Namuna asosida «Axborot texnologiyalari» mavzusida 2 sahifali chiroyli buklet/hisobot tayyorlang: "
                    "sarlavha, Word/Excel/PowerPoint/Access dasturlari jadvali, asosiy yo‘nalishlar, ishlash sxemasi, "
                    "Bill Gates iqtibosi, Xulosa va Foydalanilgan adabiyotlar."
                ),
                "allowed_extensions": ".docx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {
                    "docx_blocks": [
                        "Axborot texnologiyalari",
                        "Word",
                        "Excel",
                        "PowerPoint",
                        "Access",
                        "Xulosa",
                    ],
                    "min_blocks_match": 5,
                },
            },
            # --- EXCEL (4-8) ---
            {
                "title": "4-topshiriq (Excel): Talabalar baholari jadvali (Jami va O‘rtacha)",
                "description": (
                    "8 nafar talaba (Ali, Vali, Hasan, Husayn, Dilshod, Sardor, Madina, Zebo) ning Informatika, Matematika "
                    "va Ingliz tili baholarini jadvalga kiriting. Formula yordamida «Jami» (=SUM) va «O‘rtacha» (=AVERAGE) ustunlarini hisoblang."
                ),
                "allowed_extensions": ".xlsx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {
                    "excel_required_values": ["253", "233", "270", "203", "235", "278", "265", "224"],
                    "excel_required_formulas": ["SUM", "AVERAGE"],
                },
            },
            {
                "title": "5-topshiriq (Excel): Xodimlar ish haqi jadvali (Jami haq va To‘lov)",
                "description": (
                    "10 nafar xodim (Ali Valiyevdan Shahnoza Qodirovagacha) jadvalini kiriting. "
                    "Formula bilan «Jami haq» (Ish kunlari * Kunlik haq) va «To‘lov» (Jami haq + Bonus - Jarima) ustunlarini hisoblang."
                ),
                "allowed_extensions": ".xlsx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {
                    "excel_required_values": ["5500000", "6000000", "4000000", "4250000", "4320000", "4720000"],
                },
            },
            {
                "title": "6-topshiriq (Excel): Ombor va Savdo jadvali (Chegirma va Sof summa)",
                "description": (
                    "19 ta mahsulot (HP Pavilion ... Genius Keyboard) bo‘yicha ombor jadvalini tuzing. "
                    "Formula yordamida «Jami summa», «Chegirma summasi» va «Sof summa» ustunlarini hisoblang."
                ),
                "allowed_extensions": ".xlsx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {
                    "excel_required_values": ["30000000", "3000000", "27000000", "2700000", "2565000"],
                },
            },
            {
                "title": "7-topshiriq (Excel): Oylik Shaxsiy Byudjet va Xarajatlar Hisobi",
                "description": (
                    "2026-yil Oktyabr oyi uchun 10 ta banddan iborat shaxsiy byudjet jadvalini tuzing. "
                    "Farq (Reja - Haqiqiy), Bajarilish %, Holati, Jami Daromadlar (9 500 000 / 9 800 000) va "
                    "Jami Xarajatlar (5 800 000 / 6 200 000) qatorlarini formulalar bilan hisoblang."
                ),
                "allowed_extensions": ".xlsx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {
                    "excel_required_values": ["15300000", "9500000", "9800000", "5800000", "6200000"],
                },
            },
            {
                "title": "8-topshiriq (Excel): Umumiy IT Byudjeti va Bo‘limlar tahlili (2026 Q4)",
                "description": (
                    "11 ta IT bo‘limi (Dasturlashdan Zaxiragacha) bo‘yicha reja va haqiqat jadvalini tuzing. "
                    "Umumiy IT byudjeti ($521 000), Amalda sarflandi ($508 800), Tejalgan ($12 200), Ijro foizi (97.7%) va "
                    "har bir bo‘limning Farq, Ijro % hamda Holatini hisoblang."
                ),
                "allowed_extensions": ".xlsx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {
                    "excel_required_values": ["521000", "508800", "12200", "132000", "133700"],
                },
            },
            # --- GOOGLE FORMS & ACCESS (9-10) ---
            {
                "title": "9-topshiriq (Google Forms): «Informatika fanidan bilimlarni tekshirish» testi",
                "description": (
                    "Qo‘llanma asosida 10 ta savoldan iborat Google Forms onlayn testini yarating (Ism-familiya, Guruh, "
                    "har savol 4 variantli va 1 balldan, test rejimi yoqilgan). Tayyor formaning skrinshotini (.png/.jpg/.pdf) "
                    "yoki havolasini (.txt) yuklang."
                ),
                "allowed_extensions": ".png,.jpg,.jpeg,.webp,.pdf,.txt",
                "check_type": "media_check",
                "reference_data": {
                    "min_width": 200,
                    "min_height": 150,
                    "required_url_contains": "forms.gle|docs.google.com/forms",
                },
            },
            {
                "title": "10-topshiriq (Access): Microsoft Access ma’lumotlar bazasi",
                "description": (
                    "Video darslik (https://www.youtube.com/watch?v=UbilPfH8v5E) asosida Microsoft Access dasturida "
                    "jadvallar, formalar va so‘rovlar yarating. Tayyor .accdb/.mdb faylini yoki ish skrinshotini yuklang."
                ),
                "allowed_extensions": ".accdb,.mdb,.png,.jpg,.jpeg,.webp,.pdf",
                "check_type": "media_check",
                "reference_data": {"min_width": 200, "min_height": 150},
            },
            # --- POWERPOINT (11-13) ---
            {
                "title": "11-topshiriq (PowerPoint): 1-taqdimot",
                "description": (
                    "Microsoft PowerPoint dasturida mustaqil 1-taqdimotingizni yarating (kamida 5 ta slayd, "
                    "chiroyli dizayn, animatsiya va o‘tishlar bilan). Tayyor .pptx faylni yuklang."
                ),
                "allowed_extensions": ".pptx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {"min_slides": 5},
            },
            {
                "title": "12-topshiriq (PowerPoint): 2-taqdimot",
                "description": (
                    "Microsoft PowerPoint dasturida mustaqil 2-taqdimotingizni yarating (kamida 5 ta slayd, "
                    "grafik/jadval va vizual elementlar bilan). Tayyor .pptx faylni yuklang."
                ),
                "allowed_extensions": ".pptx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {"min_slides": 5},
            },
            {
                "title": "13-topshiriq (PowerPoint): 3-taqdimot",
                "description": (
                    "Microsoft PowerPoint dasturida mustaqil 3-taqdimotingizni yarating (kamida 5 ta slayd). "
                    "Tayyor .pptx faylni yuklang."
                ),
                "allowed_extensions": ".pptx,.pdf,.jpg,.jpeg,.png,.webp",
                "check_type": "document_check",
                "reference_data": {"min_slides": 5},
            },
            # --- CANVA TAQDIMOTLAR (14-16) ---
            {
                "title": "14-topshiriq (Canva): 1-taqdimot",
                "description": (
                    "Canva platformasida 1-taqdimotingizni tayyorlang va PDF, PPTX yoki rasm (.png/.jpg) formatida yuklang. "
                    "Diqqat: boshqa talabalar bilan bir xil fayl/rasm yuklash taqiqlanadi!"
                ),
                "allowed_extensions": ".pdf,.pptx,.png,.jpg,.jpeg,.webp",
                "check_type": "media_check",
                "reference_data": {"min_slides": 3, "min_width": 200, "min_height": 150},
            },
            {
                "title": "15-topshiriq (Canva): 2-taqdimot",
                "description": (
                    "Canva platformasida 2-taqdimotingizni tayyorlang va PDF, PPTX yoki rasm (.png/.jpg) formatida yuklang. "
                    "Diqqat: boshqa talabalar bilan bir xil fayl/rasm yuklash taqiqlanadi!"
                ),
                "allowed_extensions": ".pdf,.pptx,.png,.jpg,.jpeg,.webp",
                "check_type": "media_check",
                "reference_data": {"min_slides": 3, "min_width": 200, "min_height": 150},
            },
            {
                "title": "16-topshiriq (Canva): 3-taqdimot",
                "description": (
                    "Canva platformasida 3-taqdimotingizni tayyorlang va PDF, PPTX yoki rasm (.png/.jpg) formatida yuklang. "
                    "Diqqat: boshqa talabalar bilan bir xil fayl/rasm yuklash taqiqlanadi!"
                ),
                "allowed_extensions": ".pdf,.pptx,.png,.jpg,.jpeg,.webp",
                "check_type": "media_check",
                "reference_data": {"min_slides": 3, "min_width": 200, "min_height": 150},
            },
            # --- CANVA VIZITKALAR (17-18) ---
            {
                "title": "17-topshiriq (Canva): 1-vizitka dizayni",
                "description": (
                    "Canva dasturida o‘zingizning shaxsiy 1-vizitkangizni (tashrif qog‘ozi) yarating va .png, .jpg yoki .pdf "
                    "formatida yuklang. Har bir talabaning dizayni unikal bo‘lishi shart!"
                ),
                "allowed_extensions": ".png,.jpg,.jpeg,.webp,.pdf",
                "check_type": "media_check",
                "reference_data": {"min_width": 200, "min_height": 150},
            },
            {
                "title": "18-topshiriq (Canva): 2-vizitka dizayni",
                "description": (
                    "Canva dasturida 2-vizitka dizayningizni (masalan, biznes yoki kompaniya uchun) yarating va .png, .jpg yoki .pdf "
                    "formatida yuklang. Har bir talabaning dizayni unikal bo‘lishi shart!"
                ),
                "allowed_extensions": ".png,.jpg,.jpeg,.webp,.pdf",
                "check_type": "media_check",
                "reference_data": {"min_width": 200, "min_height": 150},
            },
        ]

        for grp in group_map.values():
            for item in real_assignments:
                db.add(
                    Assignment(
                        group_id=grp.id,
                        title=item["title"],
                        description=item["description"],
                        allowed_extensions=item["allowed_extensions"],
                        check_type=item["check_type"],
                        reference_data=json.dumps(item["reference_data"], ensure_ascii=False),
                        max_score=1,
                        is_active=True,
                    )
                )
        db.commit()
