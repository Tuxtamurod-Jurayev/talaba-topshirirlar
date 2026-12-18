import io
import os
import tempfile
from pathlib import Path

import openpyxl
from docx import Document
from PIL import Image, ImageDraw
from pptx import Presentation
import pytest
from fastapi.testclient import TestClient

# Use an isolated temporary database and uploads directory for tests
_tmp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp_dir.name) / 'test_topshiriq.db'}"
os.environ["UPLOADS_DIR"] = str(Path(_tmp_dir.name) / "uploads")

from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    engine.dispose()


def _admin_headers(client: TestClient):
    res = client.post("/api/auth/admin/login", json={"username": "admin", "password": "12345"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_seeded_groups_students_and_18_assignments(client: TestClient):
    headers = _admin_headers(client)
    groups = client.get("/api/admin/groups", headers=headers).json()
    assert len(groups) == 4

    results = client.get("/api/admin/results", headers=headers).json()
    assert len(results) == 52

    acc_id = next(g["id"] for g in groups if g["name"] == "ACC-N901U")
    acc_assigns = client.get(f"/api/admin/assignments?group_id={acc_id}", headers=headers).json()
    assert len(acc_assigns) == 18


def test_word_excel_and_pptx_verifiers(client: TestClient):
    # Login student from BAN-N902U
    s_res = client.post(
        "/api/auth/student/login",
        json={"username": "abdukarimova.sarvinoz", "password": "ban90201"},
    )
    assert s_res.status_code == 200
    s_h = {"Authorization": f"Bearer {s_res.json()['access_token']}"}
    assigns = client.get("/api/student/assignments", headers=s_h).json()

    # 1. Word assignment #3 (Axborot texnologiyalari)
    word3 = assigns[2]
    doc = Document()
    doc.add_heading("Axborot texnologiyalari", level=1)
    doc.add_paragraph("Word, Excel, PowerPoint, Access dasturlari.")
    doc.add_paragraph("Xulosa: zamonaviy texnologiyalar muhim.")
    bio_doc = io.BytesIO()
    doc.save(bio_doc)
    bio_doc.seek(0)
    r_w = client.post(
        f"/api/student/assignments/{word3['id']}/submit",
        headers=s_h,
        files={"file": ("axborot.docx", bio_doc.read(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert r_w.status_code == 200
    assert r_w.json()["status"] == "correct"
    assert r_w.json()["total_score"] == 1

    # 2. Excel assignment #4 (Talabalar baholari: SUM & AVERAGE)
    excel4 = assigns[3]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Talaba", "Inf", "Mat", "Ing", "Jami", "Ortacha"])
    rows = [
        ("Ali", 85, 78, 90, 253, "=SUM(B2:D2)"),
        ("Vali", 72, 85, 76, 233, "=AVERAGE(B3:D3)"),
        ("Hasan", 90, 92, 88, 270, 90),
        ("Husayn", 65, 70, 68, 203, 67.67),
        ("Dilshod", 78, 82, 75, 235, 78.33),
        ("Sardor", 95, 89, 94, 278, 92.67),
        ("Madina", 88, 91, 86, 265, 88.33),
        ("Zebo", 70, 74, 80, 224, 74.67),
    ]
    for r in rows:
        ws.append(list(r))
    bio_x = io.BytesIO()
    wb.save(bio_x)
    bio_x.seek(0)
    r_x = client.post(
        f"/api/student/assignments/{excel4['id']}/submit",
        headers=s_h,
        files={"file": ("baholar.xlsx", bio_x.read(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_x.status_code == 200
    assert r_x.json()["status"] == "correct"
    assert r_x.json()["total_score"] == 2

    # 3. PowerPoint assignment #11 (min 5 slides)
    pptx11 = assigns[10]
    prs = Presentation()
    for i in range(5):
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = f"Slayd {i + 1}: Axborot texnologiyalari"
    bio_p = io.BytesIO()
    prs.save(bio_p)
    bio_p.seek(0)
    r_p = client.post(
        f"/api/student/assignments/{pptx11['id']}/submit",
        headers=s_h,
        files={"file": ("taqdimot1.pptx", bio_p.read(), "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
    )
    assert r_p.status_code == 200
    assert r_p.json()["status"] == "correct"
    assert r_p.json()["total_score"] == 3


def test_image_plagiarism_detection_mustafo_and_nurulloh(client: TestClient):
    # Login Mustafo (ACC-N901U #7) and Nurulloh (ACC-N901U #13)
    m_res = client.post(
        "/api/auth/student/login",
        json={"username": "normatov.mustafo", "password": "acc90107"},
    )
    n_res = client.post(
        "/api/auth/student/login",
        json={"username": "yunusov.nurulloh", "password": "acc90113"},
    )
    assert m_res.status_code == 200
    assert n_res.status_code == 200
    m_h = {"Authorization": f"Bearer {m_res.json()['access_token']}"}
    n_h = {"Authorization": f"Bearer {n_res.json()['access_token']}"}

    m_assigns = client.get("/api/student/assignments", headers=m_h).json()
    vizitka1 = m_assigns[16]  # 17-topshiriq (Canva): 1-vizitka dizayni

    # Generate a synthetic business card image
    img = Image.new("RGB", (600, 350), color=(40, 75, 160))
    draw = ImageDraw.Draw(img)
    draw.rectangle([30, 30, 570, 320], outline=(255, 255, 255), width=6)
    draw.ellipse([60, 80, 200, 220], fill=(240, 190, 50))
    draw.rectangle([240, 120, 520, 160], fill=(255, 255, 255))

    # Mustafo uploads original PNG
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    png_buf.seek(0)
    r1 = client.post(
        f"/api/student/assignments/{vizitka1['id']}/submit",
        headers=m_h,
        files={"file": ("mustafo_vizitka.png", png_buf.read(), "image/png")},
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "correct"
    assert r1.json()["is_flagged_duplicate"] is False

    # Nurulloh uploads the SAME image resized & recompressed as JPEG (simulating Telegram download!)
    jpg_buf = io.BytesIO()
    img.resize((480, 280)).save(jpg_buf, format="JPEG", quality=80)
    jpg_buf.seek(0)
    r2 = client.post(
        f"/api/student/assignments/{vizitka1['id']}/submit",
        headers=n_h,
        files={"file": ("nurulloh_vizitka.jpg", jpg_buf.read(), "image/jpeg")},
    )
    assert r2.status_code == 200
    assert r2.json()["is_flagged_duplicate"] is True

    # Verify Admin receives the PlagiarismAlert naming Mustafo and Nurulloh!
    admin_h = _admin_headers(client)
    alerts = client.get("/api/admin/alerts", headers=admin_h).json()
    assert len(alerts) >= 1
    alert = alerts[0]
    assert "Mustafo" in alert["message"]
    assert "Nurulloh" in alert["message"]
    assert alert["match_type"] == "similar_image"
    assert alert["is_resolved"] is False

    # Admin resolves the alert
    res_al = client.put(f"/api/admin/alerts/{alert['id']}/resolve", headers=admin_h)
    assert res_al.status_code == 200
    assert res_al.json()["is_resolved"] is True


def test_screenshot_jpg_on_excel_blank_image_and_corrupted_file(client: TestClient):
    s_res = client.post(
        "/api/auth/student/login",
        json={"username": "abdulboqiyev.abdulloh", "password": "bma90101"},
    )
    assert s_res.status_code == 200
    s_h = {"Authorization": f"Bearer {s_res.json()['access_token']}"}
    assigns = client.get("/api/student/assignments", headers=s_h).json()
    excel5 = assigns[4]  # 5-topshiriq (Excel)

    # 1. Corrupted fake .jpg -> safely returns wrong (no 500 error)
    r_corrupt = client.post(
        f"/api/student/assignments/{excel5['id']}/submit",
        headers=s_h,
        files={"file": ("fake.jpg", b"not-a-real-image-bytes", "image/jpeg")},
    )
    assert r_corrupt.status_code == 200
    assert r_corrupt.json()["status"] == "wrong"

    # 2. Solid blank white image -> rejected as blank
    blank = Image.new("RGB", (500, 350), color=(255, 255, 255))
    b_buf = io.BytesIO()
    blank.save(b_buf, format="PNG")
    b_buf.seek(0)
    r_blank = client.post(
        f"/api/student/assignments/{excel5['id']}/submit",
        headers=s_h,
        files={"file": ("blank.png", b_buf.read(), "image/png")},
    )
    assert r_blank.status_code == 200
    assert r_blank.json()["status"] == "wrong"

    # 3. Valid screenshot .JPG (uppercase extension!) of Excel work -> accepted!
    shot = Image.new("RGB", (640, 400), color=(250, 250, 252))
    d = ImageDraw.Draw(shot)
    for y in range(20, 360, 40):
        d.rectangle([20, y, 620, y + 30], outline=(30, 64, 175), width=2)
    s_buf = io.BytesIO()
    shot.save(s_buf, format="JPEG")
    s_buf.seek(0)
    r_ok = client.post(
        f"/api/student/assignments/{excel5['id']}/submit",
        headers=s_h,
        files={"file": ("EXCEL_ISHIM.JPG", s_buf.read(), "image/jpeg")},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "correct"
    assert r_ok.json()["total_score"] == 1

    # 4. Group Leaderboard returns student's own group ranked
    lb = client.get("/api/student/leaderboard", headers=s_h)
    assert lb.status_code == 200
    assert lb.json()["group_name"] == "BMA-N901U"
    assert lb.json()["leaderboard"][0]["is_me"] is True

    # 5. Deadline enforcement: set past deadline on assignment #6 -> submission blocked
    admin_h = _admin_headers(client)
    a6 = assigns[5]
    upd = client.put(
        f"/api/admin/assignments/{a6['id']}",
        headers=admin_h,
        data={"deadline": "2020-01-01T00:00"},
    )
    assert upd.status_code == 200
    expired_try = client.post(
        f"/api/student/assignments/{a6['id']}/submit",
        headers=s_h,
        files={"file": ("late.jpg", s_buf.getvalue(), "image/jpeg")},
    )
    assert expired_try.status_code == 400
    assert "muddati" in expired_try.json()["detail"].lower()

    # 6. Admin password change works
    pw_res = client.put(
        "/api/admin/password",
        headers=admin_h,
        json={"current_password": "12345", "new_password": "newpass99"},
    )
    assert pw_res.status_code == 200
    new_login = client.post("/api/auth/admin/login", json={"username": "admin", "password": "newpass99"})
    assert new_login.status_code == 200

    # Reset admin password back to 12345 for any subsequent tests
    new_admin_h = {"Authorization": f"Bearer {new_login.json()['access_token']}"}
    reset_res = client.put(
        "/api/admin/password",
        headers=new_admin_h,
        json={"current_password": "newpass99", "new_password": "12345"},
    )
    assert reset_res.status_code == 200


def test_api_404_and_delete_assignment_cascades(client: TestClient):
    # Unknown /api/* routes must return 404 (not SPA index.html)
    not_found = client.get("/api/does-not-exist")
    assert not_found.status_code == 404

    admin_h = _admin_headers(client)
    groups = client.get("/api/admin/groups", headers=admin_h).json()
    bma_id = next(g["id"] for g in groups if g["name"] == "BMA-N901U")

    # Create a temporary assignment, submit to it, then delete it and verify score recalculates cleanly
    create_res = client.post(
        "/api/admin/assignments",
        headers=admin_h,
        data={
            "group_target": str(bma_id),
            "title": "Temp Delete Test",
            "description": "Test",
            "allowed_extensions": ".txt",
            "check_type": "exact_match",
            "reference_data": '{"reference_text": "hello world"}',
            "is_active": "true",
        },
    )
    assert create_res.status_code == 201
    temp_id = create_res.json()[0]["id"]

    s_res = client.post(
        "/api/auth/student/login",
        json={"username": "abdulboqiyev.abdulloh", "password": "bma90101"},
    )
    s_h = {"Authorization": f"Bearer {s_res.json()['access_token']}"}
    score_before = client.get("/api/student/me", headers=s_h).json()["total_score"]

    sub_res = client.post(
        f"/api/student/assignments/{temp_id}/submit",
        headers=s_h,
        files={"file": ("ans.txt", b"hello world", "text/plain")},
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["status"] == "correct"
    assert sub_res.json()["total_score"] == score_before + 1

    del_res = client.delete(f"/api/admin/assignments/{temp_id}", headers=admin_h)
    assert del_res.status_code == 200

    score_after = client.get("/api/student/me", headers=s_h).json()["total_score"]
    assert score_after == score_before

    # Dashboard & results remain consistent
    dash = client.get("/api/admin/dashboard", headers=admin_h)
    assert dash.status_code == 200
    assert dash.json()["total_students"] == 52


