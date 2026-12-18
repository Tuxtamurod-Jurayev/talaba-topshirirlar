from datetime import datetime, timezone
import csv
import io
import json
import uuid
from pathlib import Path
from typing import Optional

import openpyxl
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from ..auth import get_current_admin, verify_password, hash_password
from ..config import REFERENCES_DIR, SAMPLES_DIR, MAX_UPLOAD_SIZE_BYTES, UPLOAD_CHUNK_SIZE
from ..database import get_db
from ..models import Admin, Group, Student, Assignment, Submission, PlagiarismAlert
from ..schemas import GroupUpdateRequest, OverrideSubmissionRequest, ChangePasswordRequest
from ..scoring import recalculate_student_score
from ..verifier import sanitize_filename, read_upload_limited

router = APIRouter(prefix="/api/admin", tags=["Admin"])


def _safe_spreadsheet_cell(value: str) -> str:
    """Prevent CSV/Excel formula injection for untrusted text fields."""
    if value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


# ---------------------- DASHBOARD ----------------------
@router.get("/dashboard")
def get_dashboard(
    group_id: Optional[int] = Query(default=None),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    groups = db.query(Group).order_by(Group.id.asc()).all()

    # Aggregate student stats per group in 1 query
    student_stats_rows = (
        db.query(
            Student.group_id,
            func.count(Student.id),
            func.coalesce(func.sum(Student.total_score), 0),
        )
        .group_by(Student.group_id)
        .all()
    )
    student_stats_by_group = {gid: (cnt, score_sum) for gid, cnt, score_sum in student_stats_rows}

    # Aggregate assignment counts per group in 1 query
    assign_stats_rows = (
        db.query(
            Assignment.group_id,
            func.count(Assignment.id),
            func.coalesce(func.sum(case((Assignment.is_active == True, 1), else_=0)), 0),
        )
        .group_by(Assignment.group_id)
        .all()
    )
    assign_stats_by_group = {gid: (total_cnt, active_cnt) for gid, total_cnt, active_cnt in assign_stats_rows}

    # Aggregate submission counts per group in 1 query
    sub_stats_rows = (
        db.query(
            Student.group_id,
            func.count(Submission.id),
            func.coalesce(func.sum(case((Submission.status == "correct", 1), else_=0)), 0),
        )
        .join(Student, Submission.student_id == Student.id)
        .group_by(Student.group_id)
        .all()
    )
    sub_stats_by_group = {gid: (total_cnt, correct_cnt) for gid, total_cnt, correct_cnt in sub_stats_rows}

    if group_id:
        total_students, score_sum = student_stats_by_group.get(group_id, (0, 0))
        total_assignments = assign_stats_by_group.get(group_id, (0, 0))[0]
        total_submissions, correct_submissions = sub_stats_by_group.get(group_id, (0, 0))
    else:
        total_students = sum(v[0] for v in student_stats_by_group.values())
        score_sum = sum(v[1] for v in student_stats_by_group.values())
        total_assignments = sum(v[0] for v in assign_stats_by_group.values())
        total_submissions = sum(v[0] for v in sub_stats_by_group.values())
        correct_submissions = sum(v[1] for v in sub_stats_by_group.values())

    avg_score = round(score_sum / total_students, 2) if total_students else 0.0

    group_stats = []
    for g in groups:
        g_student_cnt, g_score_sum = student_stats_by_group.get(g.id, (0, 0))
        _, g_active_assigns = assign_stats_by_group.get(g.id, (0, 0))
        g_subs = sub_stats_by_group.get(g.id, (0, 0))[0]
        g_avg = round(g_score_sum / g_student_cnt, 2) if g_student_cnt else 0.0
        group_stats.append(
            {
                "id": g.id,
                "name": g.name,
                "code": g.code,
                "student_count": g_student_cnt,
                "assignment_count": g_active_assigns,
                "submission_count": g_subs,
                "avg_score": g_avg,
            }
        )

    unresolved_alerts = db.query(func.count(PlagiarismAlert.id)).filter(PlagiarismAlert.is_resolved == False).scalar() or 0

    return {
        "total_students": total_students,
        "total_submissions": total_submissions,
        "correct_submissions": correct_submissions,
        "total_assignments": total_assignments,
        "avg_score": avg_score,
        "unresolved_alerts": unresolved_alerts,
        "groups": group_stats,
    }


# ---------------------- GROUPS ----------------------
@router.get("/groups")
def get_admin_groups(
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    groups = db.query(Group).order_by(Group.id.asc()).all()
    student_counts = dict(
        db.query(Student.group_id, func.count(Student.id)).group_by(Student.group_id).all()
    )
    assign_counts = dict(
        db.query(Assignment.group_id, func.count(Assignment.id)).group_by(Assignment.group_id).all()
    )
    return [
        {
            "id": g.id,
            "name": g.name,
            "code": g.code,
            "student_count": student_counts.get(g.id, 0),
            "assignment_count": assign_counts.get(g.id, 0),
        }
        for g in groups
    ]


@router.put("/groups/{group_id}")
def update_group(
    group_id: int,
    body: GroupUpdateRequest,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    group = db.query(Group).filter(Group.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Guruh topilmadi.")
    group.name = body.name.strip()
    db.commit()
    db.refresh(group)
    return {"id": group.id, "name": group.name, "code": group.code}


# ---------------------- ASSIGNMENTS CRUD ----------------------
def _serialize_assignment(
    a: Assignment,
    db: Session,
    group_map: Optional[dict[int, str]] = None,
    sub_stats_map: Optional[dict[int, tuple[int, int]]] = None,
) -> dict:
    if group_map is not None:
        group_name = group_map.get(a.group_id, "")
    else:
        group = db.query(Group).filter(Group.id == a.group_id).first()
        group_name = group.name if group else ""

    if sub_stats_map is not None:
        subs_count, correct_count = sub_stats_map.get(a.id, (0, 0))
    else:
        subs_count = db.query(func.count(Submission.id)).filter(Submission.assignment_id == a.id).scalar() or 0
        correct_count = (
            db.query(func.count(Submission.id))
            .filter(Submission.assignment_id == a.id, Submission.status == "correct")
            .scalar()
            or 0
        )
    try:
        ref_obj = json.loads(a.reference_data or "{}")
    except json.JSONDecodeError:
        ref_obj = {}

    return {
        "id": a.id,
        "group_id": a.group_id,
        "group_name": group_name,
        "title": a.title,
        "description": a.description,
        "allowed_extensions": a.allowed_extensions,
        "check_type": a.check_type,
        "reference_data": ref_obj,
        "has_sample_file": bool(a.sample_file_path and Path(a.sample_file_path).exists()),
        "sample_filename": a.sample_filename,
        "max_score": a.max_score,
        "is_active": a.is_active,
        "deadline": a.deadline.isoformat() if a.deadline else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "submissions_count": subs_count,
        "correct_count": correct_count,
    }


@router.get("/assignments")
def list_admin_assignments(
    group_id: Optional[int] = Query(default=None),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Assignment)
    if group_id:
        q = q.filter(Assignment.group_id == group_id)
    assignments = q.order_by(Assignment.group_id.asc(), Assignment.id.asc()).all()
    if not assignments:
        return []

    group_map = {g.id: g.name for g in db.query(Group).all()}
    assign_ids = [a.id for a in assignments]
    sub_stats_rows = (
        db.query(
            Submission.assignment_id,
            func.count(Submission.id),
            func.coalesce(func.sum(case((Submission.status == "correct", 1), else_=0)), 0),
        )
        .filter(Submission.assignment_id.in_(assign_ids))
        .group_by(Submission.assignment_id)
        .all()
    )
    sub_stats_map = {aid: (tot, corr) for aid, tot, corr in sub_stats_rows}
    return [_serialize_assignment(a, db, group_map=group_map, sub_stats_map=sub_stats_map) for a in assignments]


def _parse_deadline(deadline_str: Optional[str]) -> Optional[datetime]:
    if not deadline_str or not deadline_str.strip():
        return None
    raw = deadline_str.strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        raise HTTPException(status_code=400, detail="Muddat (deadline) formati noto‘g‘ri.")


@router.put("/password")
def change_admin_password(
    body: ChangePasswordRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current_password, admin.password_hash):
        raise HTTPException(status_code=400, detail="Joriy parol noto‘g‘ri.")
    admin.password_hash = hash_password(body.new_password)
    db.commit()
    return {"detail": "Admin paroli muvaffaqiyatli o‘zgartirildi."}


@router.post("/assignments", status_code=status.HTTP_201_CREATED)
async def create_assignment(
    group_target: str = Form(...),  # "all" or group_id string e.g. "1"
    title: str = Form(...),
    description: str = Form(""),
    allowed_extensions: str = Form(".txt,.py,.html,.js,.csv,.json,.sql,.xlsx,.docx,.jpg,.png,.pdf"),
    check_type: str = Form("exact_match"),
    reference_data: str = Form("{}"),
    is_active: bool = Form(True),
    deadline: Optional[str] = Form(default=None),
    reference_file: Optional[UploadFile] = File(default=None),
    sample_file: Optional[UploadFile] = File(default=None),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if check_type not in ("exact_match", "rule_based", "document_check", "media_check"):
        raise HTTPException(status_code=400, detail="Noto‘g‘ri tekshirish turi.")

    try:
        ref_dict = json.loads(reference_data or "{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="reference_data noto‘g‘ri JSON formatda.")

    # Resolve target groups
    if group_target == "all":
        target_groups = db.query(Group).order_by(Group.id.asc()).all()
    else:
        try:
            gid = int(group_target)
        except ValueError:
            raise HTTPException(status_code=400, detail="Noto‘g‘ri guruh tanlandi.")
        grp = db.query(Group).filter(Group.id == gid).first()
        if not grp:
            raise HTTPException(status_code=404, detail="Guruh topilmadi.")
        target_groups = [grp]

    # Save optional reference file
    if reference_file and reference_file.filename:
        try:
            ref_bytes = await read_upload_limited(reference_file, MAX_UPLOAD_SIZE_BYTES, UPLOAD_CHUNK_SIZE)
        except ValueError:
            raise HTTPException(status_code=400, detail="Etalon fayl hajmi 10 MB dan oshmasligi kerak.")
        safe_ref = sanitize_filename(reference_file.filename)
        ref_path = REFERENCES_DIR / f"ref_{uuid.uuid4().hex[:10]}_{safe_ref}"
        ref_path.write_bytes(ref_bytes)
        ref_dict["reference_file_path"] = str(ref_path)
        ref_dict["reference_filename"] = safe_ref

    # Save optional sample file
    sample_path_str = None
    sample_filename_str = None
    if sample_file and sample_file.filename:
        try:
            smp_bytes = await read_upload_limited(sample_file, MAX_UPLOAD_SIZE_BYTES, UPLOAD_CHUNK_SIZE)
        except ValueError:
            raise HTTPException(status_code=400, detail="Namunaviy fayl hajmi 10 MB dan oshmasligi kerak.")
        safe_smp = sanitize_filename(sample_file.filename)
        smp_path = SAMPLES_DIR / f"smp_{uuid.uuid4().hex[:10]}_{safe_smp}"
        smp_path.write_bytes(smp_bytes)
        sample_path_str = str(smp_path)
        sample_filename_str = safe_smp

    parsed_deadline = _parse_deadline(deadline)
    created = []
    for grp in target_groups:
        a = Assignment(
            group_id=grp.id,
            title=title.strip(),
            description=description.strip(),
            allowed_extensions=allowed_extensions.strip(),
            check_type=check_type,
            reference_data=json.dumps(ref_dict, ensure_ascii=False),
            sample_file_path=sample_path_str,
            sample_filename=sample_filename_str,
            max_score=1,
            is_active=is_active,
            deadline=parsed_deadline,
        )
        db.add(a)
        db.flush()
        created.append(a)

    db.commit()
    return [_serialize_assignment(a, db) for a in created]


@router.put("/assignments/{assignment_id}")
async def update_assignment(
    assignment_id: int,
    group_id: Optional[int] = Form(default=None),
    title: Optional[str] = Form(default=None),
    description: Optional[str] = Form(default=None),
    allowed_extensions: Optional[str] = Form(default=None),
    check_type: Optional[str] = Form(default=None),
    reference_data: Optional[str] = Form(default=None),
    is_active: Optional[bool] = Form(default=None),
    deadline: Optional[str] = Form(default=None),
    reference_file: Optional[UploadFile] = File(default=None),
    sample_file: Optional[UploadFile] = File(default=None),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    a = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Topshiriq topilmadi.")

    if group_id is not None:
        grp = db.query(Group).filter(Group.id == group_id).first()
        if not grp:
            raise HTTPException(status_code=404, detail="Guruh topilmadi.")
        a.group_id = group_id
    if title is not None:
        a.title = title.strip()
    if description is not None:
        a.description = description.strip()
    if allowed_extensions is not None:
        a.allowed_extensions = allowed_extensions.strip()
    if check_type is not None:
        if check_type not in ("exact_match", "rule_based", "document_check", "media_check"):
            raise HTTPException(status_code=400, detail="Noto‘g‘ri tekshirish turi.")
        a.check_type = check_type
    if is_active is not None:
        a.is_active = is_active
    if deadline is not None:
        a.deadline = _parse_deadline(deadline)

    try:
        current_ref = json.loads(a.reference_data or "{}")
    except json.JSONDecodeError:
        current_ref = {}

    if reference_data is not None:
        try:
            new_ref = json.loads(reference_data or "{}")
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="reference_data noto‘g‘ri JSON formatda.")
        # Preserve existing reference_file_path if not overwritten
        if "reference_file_path" not in new_ref and "reference_file_path" in current_ref:
            new_ref["reference_file_path"] = current_ref["reference_file_path"]
            new_ref["reference_filename"] = current_ref.get("reference_filename")
        current_ref = new_ref

    if reference_file and reference_file.filename:
        try:
            ref_bytes = await read_upload_limited(reference_file, MAX_UPLOAD_SIZE_BYTES, UPLOAD_CHUNK_SIZE)
        except ValueError:
            raise HTTPException(status_code=400, detail="Etalon fayl hajmi 10 MB dan oshmasligi kerak.")
        safe_ref = sanitize_filename(reference_file.filename)
        ref_path = REFERENCES_DIR / f"ref_{uuid.uuid4().hex[:10]}_{safe_ref}"
        ref_path.write_bytes(ref_bytes)
        current_ref["reference_file_path"] = str(ref_path)
        current_ref["reference_filename"] = safe_ref

    a.reference_data = json.dumps(current_ref, ensure_ascii=False)

    if sample_file and sample_file.filename:
        try:
            smp_bytes = await read_upload_limited(sample_file, MAX_UPLOAD_SIZE_BYTES, UPLOAD_CHUNK_SIZE)
        except ValueError:
            raise HTTPException(status_code=400, detail="Namunaviy fayl hajmi 10 MB dan oshmasligi kerak.")
        safe_smp = sanitize_filename(sample_file.filename)
        smp_path = SAMPLES_DIR / f"smp_{uuid.uuid4().hex[:10]}_{safe_smp}"
        smp_path.write_bytes(smp_bytes)
        a.sample_file_path = str(smp_path)
        a.sample_filename = safe_smp

    db.commit()
    db.refresh(a)
    return _serialize_assignment(a, db)


@router.delete("/assignments/{assignment_id}")
def delete_assignment(
    assignment_id: int,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    a = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Topshiriq topilmadi.")

    sub_rows = (
        db.query(Submission.id, Submission.student_id, Submission.file_path)
        .filter(Submission.assignment_id == assignment_id)
        .all()
    )
    sub_ids = [r[0] for r in sub_rows]
    affected_student_ids = list({r[1] for r in sub_rows})
    file_paths_to_clean = [r[2] for r in sub_rows if r[2]]

    # Explicitly remove related PlagiarismAlert records
    db.query(PlagiarismAlert).filter(PlagiarismAlert.assignment_id == assignment_id).delete(
        synchronize_session=False
    )
    if sub_ids:
        db.query(PlagiarismAlert).filter(
            (PlagiarismAlert.submission1_id.in_(sub_ids)) | (PlagiarismAlert.submission2_id.in_(sub_ids))
        ).delete(synchronize_session=False)

    db.delete(a)
    db.flush()
    for sid in affected_student_ids:
        recalculate_student_score(db, sid)
    db.commit()

    # Clean up submission files on disk after successful commit
    for fp in file_paths_to_clean:
        try:
            Path(fp).unlink(missing_ok=True)
        except OSError:
            pass

    return {"detail": "Topshiriq o‘chirildi."}


# ---------------------- RESULTS & RATING ----------------------
def _build_results_rows(db: Session, group_id: Optional[int], search: Optional[str]):
    q = db.query(Student).join(Group, Student.group_id == Group.id)
    if group_id:
        q = q.filter(Student.group_id == group_id)
    students = q.order_by(Student.total_score.desc(), Student.last_active_at.desc()).all()

    search_low = search.strip().lower() if search else ""
    group_map = {g.id: g.name for g in db.query(Group).all()}

    # Count active assignments per group in 1 aggregate query
    assign_count_map = dict(
        db.query(Assignment.group_id, func.count(Assignment.id))
        .filter(Assignment.is_active == True)
        .group_by(Assignment.group_id)
        .all()
    )

    rows = []
    for s in students:
        full_name = s.full_name or f"{s.last_name} {s.first_name}"
        if search_low and search_low not in full_name.lower() and search_low not in (s.username or "").lower():
            continue
        rows.append(
            {
                "id": s.id,
                "username": s.username,
                "initial_password": s.initial_password or "",
                "first_name": s.first_name,
                "last_name": s.last_name,
                "full_name": full_name,
                "group_id": s.group_id,
                "group_name": group_map.get(s.group_id, ""),
                "completed_count": s.total_score,
                "total_assignments": assign_count_map.get(s.group_id, 0),
                "total_score": s.total_score,
                "last_active_at": s.last_active_at.isoformat() if s.last_active_at else None,
            }
        )
    return rows


@router.get("/results")
def get_admin_results(
    group_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return _build_results_rows(db, group_id, search)


@router.get("/students/{student_id}/submissions")
def get_student_submissions(
    student_id: int,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Talaba topilmadi.")
    group = db.query(Group).filter(Group.id == student.group_id).first()

    submissions = (
        db.query(Submission)
        .filter(Submission.student_id == student.id)
        .order_by(Submission.submitted_at.desc(), Submission.id.desc())
        .all()
    )

    assignment_map = {
        a.id: a.title for a in db.query(Assignment).filter(Assignment.group_id == student.group_id).all()
    }

    return {
        "student": {
            "id": student.id,
            "username": student.username,
            "first_name": student.first_name,
            "last_name": student.last_name,
            "full_name": student.full_name or f"{student.last_name} {student.first_name}",
            "group_id": student.group_id,
            "group_name": group.name if group else "",
            "total_score": student.total_score,
        },
        "submissions": [
            {
                "id": sub.id,
                "assignment_id": sub.assignment_id,
                "assignment_title": assignment_map.get(sub.assignment_id, f"Topshiriq #{sub.assignment_id}"),
                "original_filename": sub.original_filename,
                "status": sub.status,
                "score_awarded": sub.score_awarded,
                "feedback_message": sub.feedback_message,
                "submitted_at": sub.submitted_at.isoformat() if sub.submitted_at else None,
            }
            for sub in submissions
        ],
    }


@router.put("/submissions/{submission_id}/override")
def override_submission(
    submission_id: int,
    body: OverrideSubmissionRequest,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    sub = db.query(Submission).filter(Submission.id == submission_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Yuklangan topshiriq topilmadi.")

    sub.status = body.status
    sub.score_awarded = 1 if body.status == "correct" else 0
    if body.feedback_message is not None:
        sub.feedback_message = body.feedback_message.strip()
    else:
        sub.feedback_message = (
            "Admin tomonidan «To‘g‘ri» deb tasdiqlandi (+1 ball)."
            if body.status == "correct"
            else "Admin tomonidan «Xato» deb belgilandi (0 ball)."
        )

    db.flush()
    new_total = recalculate_student_score(db, sub.student_id)
    db.commit()
    db.refresh(sub)

    return {
        "id": sub.id,
        "status": sub.status,
        "score_awarded": sub.score_awarded,
        "feedback_message": sub.feedback_message,
        "student_total_score": new_total,
    }


@router.get("/submissions/{submission_id}/download")
def download_submission_file(
    submission_id: int,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    sub = db.query(Submission).filter(Submission.id == submission_id).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Yuklangan fayl topilmadi.")
    fpath = Path(sub.file_path)
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Fayl serverda mavjud emas.")
    return FileResponse(
        path=str(fpath),
        filename=sub.original_filename or fpath.name,
        media_type="application/octet-stream",
    )


@router.get("/results/export")
def export_results(
    format: str = Query(default="xlsx", pattern="^(xlsx|csv)$"),
    group_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rows = _build_results_rows(db, group_id, search)

    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["№", "F.I.Sh.", "Guruh", "Bajarilgan / Jami", "Umumiy ball", "Oxirgi faollik"])
        for idx, r in enumerate(rows, start=1):
            writer.writerow(
                [
                    idx,
                    _safe_spreadsheet_cell(r["full_name"]),
                    _safe_spreadsheet_cell(r["group_name"]),
                    f"{r['completed_count']} / {r['total_assignments']}",
                    r["total_score"],
                    r["last_active_at"] or "",
                ]
            )
        csv_bytes = ("\ufeff" + output.getvalue()).encode("utf-8")
        return StreamingResponse(
            io.BytesIO(csv_bytes),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="natijalar.csv"'},
        )

    # Excel (.xlsx) export
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Natijalar"
    headers = ["№", "F.I.Sh.", "Guruh", "Bajarilgan / Jami", "Umumiy ball", "Oxirgi faollik"]
    ws.append(headers)
    for idx, r in enumerate(rows, start=1):
        ws.append(
            [
                idx,
                _safe_spreadsheet_cell(r["full_name"]),
                _safe_spreadsheet_cell(r["group_name"]),
                f"{r['completed_count']} / {r['total_assignments']}",
                r["total_score"],
                r["last_active_at"] or "",
            ]
        )

    # Auto-fit column widths
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    return StreamingResponse(
        bio,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="natijalar.xlsx"'},
    )


@router.get("/credentials/export")
def export_student_credentials(
    format: str = Query(default="xlsx", pattern="^(xlsx|csv)$"),
    group_id: Optional[int] = Query(default=None),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Student).join(Group, Student.group_id == Group.id)
    if group_id:
        q = q.filter(Student.group_id == group_id)
    students = q.order_by(Student.group_id.asc(), Student.id.asc()).all()
    group_map = {g.id: g.name for g in db.query(Group).all()}

    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["№", "Guruh", "F.I.Sh.", "Login", "Parol"])
        for idx, s in enumerate(students, start=1):
            writer.writerow(
                [
                    idx,
                    _safe_spreadsheet_cell(group_map.get(s.group_id, "")),
                    _safe_spreadsheet_cell(s.full_name or f"{s.last_name} {s.first_name}"),
                    _safe_spreadsheet_cell(s.username),
                    _safe_spreadsheet_cell(s.initial_password or ""),
                ]
            )
        csv_bytes = ("\ufeff" + output.getvalue()).encode("utf-8")
        return StreamingResponse(
            io.BytesIO(csv_bytes),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="talabalar_login_parol.csv"'},
        )

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Login va Parollar"
    ws.append(["№", "Guruh", "F.I.Sh.", "Login", "Parol"])
    for idx, s in enumerate(students, start=1):
        ws.append(
            [
                idx,
                _safe_spreadsheet_cell(group_map.get(s.group_id, "")),
                _safe_spreadsheet_cell(s.full_name or f"{s.last_name} {s.first_name}"),
                _safe_spreadsheet_cell(s.username),
                _safe_spreadsheet_cell(s.initial_password or ""),
            ]
        )

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 48)

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    return StreamingResponse(
        bio,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="talabalar_login_parol.xlsx"'},
    )


# ---------------------- PLAGIARISM ALERTS ----------------------
@router.get("/alerts")
def get_plagiarism_alerts(
    unresolved_only: bool = Query(default=False),
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PlagiarismAlert)
    if unresolved_only:
        q = q.filter(PlagiarismAlert.is_resolved == False)
    alerts = q.order_by(PlagiarismAlert.is_resolved.asc(), PlagiarismAlert.created_at.desc()).all()
    if not alerts:
        return []

    student_ids = {al.student1_id for al in alerts} | {al.student2_id for al in alerts}
    assign_ids = {al.assignment_id for al in alerts}
    sub_ids = {al.submission1_id for al in alerts} | {al.submission2_id for al in alerts}

    student_map = {s.id: s for s in db.query(Student).filter(Student.id.in_(student_ids)).all()}
    group_ids = {s.group_id for s in student_map.values()}
    group_map = {g.id: g.name for g in db.query(Group).filter(Group.id.in_(group_ids)).all()} if group_ids else {}
    assign_map = {a.id: a.title for a in db.query(Assignment).filter(Assignment.id.in_(assign_ids)).all()}
    sub_map = {s.id: s for s in db.query(Submission).filter(Submission.id.in_(sub_ids)).all()}

    out = []
    for al in alerts:
        s1 = student_map.get(al.student1_id)
        s2 = student_map.get(al.student2_id)
        sub1 = sub_map.get(al.submission1_id)
        sub2 = sub_map.get(al.submission2_id)
        out.append(
            {
                "id": al.id,
                "assignment_id": al.assignment_id,
                "assignment_title": assign_map.get(al.assignment_id, f"Topshiriq #{al.assignment_id}"),
                "student1_id": al.student1_id,
                "student1_name": (s1.full_name or f"{s1.last_name} {s1.first_name}") if s1 else "",
                "student1_group": group_map.get(s1.group_id, "") if s1 else "",
                "submission1_id": al.submission1_id,
                "submission1_filename": sub1.original_filename if sub1 else "",
                "submission1_status": sub1.status if sub1 else "",
                "student2_id": al.student2_id,
                "student2_name": (s2.full_name or f"{s2.last_name} {s2.first_name}") if s2 else "",
                "student2_group": group_map.get(s2.group_id, "") if s2 else "",
                "submission2_id": al.submission2_id,
                "submission2_filename": sub2.original_filename if sub2 else "",
                "submission2_status": sub2.status if sub2 else "",
                "match_type": al.match_type,
                "similarity_pct": al.similarity_pct,
                "message": al.message,
                "is_resolved": al.is_resolved,
                "created_at": al.created_at.isoformat() if al.created_at else None,
            }
        )
    return out


@router.put("/alerts/{alert_id}/resolve")
def resolve_plagiarism_alert(
    alert_id: int,
    _: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    al = db.query(PlagiarismAlert).filter(PlagiarismAlert.id == alert_id).first()
    if not al:
        raise HTTPException(status_code=404, detail="Ogohlantirish topilmadi.")
    al.is_resolved = True
    db.commit()
    return {"id": al.id, "is_resolved": True}
