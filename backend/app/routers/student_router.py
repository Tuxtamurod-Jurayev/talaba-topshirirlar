from datetime import timezone
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..auth import get_current_student
from ..config import SUBMISSIONS_DIR, MAX_UPLOAD_SIZE_BYTES, UPLOAD_CHUNK_SIZE
from ..database import get_db
from ..models import Student, Assignment, Submission, Group, utcnow
from ..scoring import recalculate_student_score
from ..verifier import (
    sanitize_filename,
    validate_extension,
    verify_submission,
    extract_text_for_plagiarism,
    read_upload_limited,
)
from ..plagiarism import (
    compute_sha256,
    compute_image_dhash,
    compute_content_hash,
    check_and_record_plagiarism,
)

router = APIRouter(prefix="/api/student", tags=["Student"])


@router.get("/me")
def get_student_me(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    group = db.query(Group).filter(Group.id == student.group_id).first()
    total_assignments = (
        db.query(Assignment)
        .filter(Assignment.group_id == student.group_id, Assignment.is_active == True)
        .count()
    )
    old_score = student.total_score
    score = recalculate_student_score(db, student.id)
    if score != old_score:
        db.commit()

    return {
        "id": student.id,
        "username": student.username,
        "first_name": student.first_name,
        "last_name": student.last_name,
        "full_name": student.full_name or f"{student.last_name} {student.first_name}",
        "group_id": student.group_id,
        "group_name": group.name if group else "",
        "total_score": score,
        "total_assignments": total_assignments,
        "completed_assignments": score,
    }


@router.get("/assignments")
def get_student_assignments(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    assignments = (
        db.query(Assignment)
        .filter(Assignment.group_id == student.group_id, Assignment.is_active == True)
        .order_by(Assignment.id.asc())
        .all()
    )

    submissions = (
        db.query(Submission)
        .filter(Submission.student_id == student.id)
        .order_by(Submission.submitted_at.desc(), Submission.id.desc())
        .all()
    )

    # Group submissions by assignment_id: if any submission is 'correct', prefer that one
    sub_by_assignment = {}
    for sub in submissions:
        existing = sub_by_assignment.get(sub.assignment_id)
        if not existing:
            sub_by_assignment[sub.assignment_id] = sub
        elif existing.status != "correct" and sub.status == "correct":
            sub_by_assignment[sub.assignment_id] = sub

    now_utc = utcnow()
    result = []
    for idx, a in enumerate(assignments, start=1):
        sub = sub_by_assignment.get(a.id)
        dl = a.deadline
        is_expired = False
        if dl:
            dl_utc = dl if dl.tzinfo else dl.replace(tzinfo=timezone.utc)
            is_expired = now_utc > dl_utc
        result.append(
            {
                "id": a.id,
                "order_index": idx,
                "title": a.title,
                "description": a.description,
                "allowed_extensions": a.allowed_extensions,
                "check_type": a.check_type,
                "max_score": a.max_score,
                "deadline": dl.isoformat() if dl else None,
                "is_expired": is_expired,
                "has_sample_file": bool(a.sample_file_path and Path(a.sample_file_path).exists()),
                "sample_filename": a.sample_filename,
                "status": sub.status if sub else "not_submitted",
                "score_awarded": sub.score_awarded if sub else 0,
                "feedback_message": sub.feedback_message if sub else None,
                "last_filename": sub.original_filename if sub else None,
                "last_submitted_at": sub.submitted_at.isoformat() if sub and sub.submitted_at else None,
            }
        )
    return result


@router.get("/leaderboard")
def get_group_leaderboard(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    group = db.query(Group).filter(Group.id == student.group_id).first()
    total_assignments = (
        db.query(Assignment)
        .filter(Assignment.group_id == student.group_id, Assignment.is_active == True)
        .count()
    )
    peers = (
        db.query(Student)
        .filter(Student.group_id == student.group_id)
        .order_by(Student.total_score.desc(), Student.last_active_at.asc(), Student.id.asc())
        .all()
    )
    return {
        "group_name": group.name if group else "",
        "total_assignments": total_assignments,
        "leaderboard": [
            {
                "rank": idx,
                "student_id": p.id,
                "full_name": p.full_name or f"{p.last_name} {p.first_name}",
                "total_score": p.total_score,
                "is_me": p.id == student.id,
            }
            for idx, p in enumerate(peers, start=1)
        ],
    }


@router.get("/assignments/{assignment_id}/sample")
def download_sample_file(
    assignment_id: int,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    assignment = (
        db.query(Assignment)
        .filter(
            Assignment.id == assignment_id,
            Assignment.group_id == student.group_id,
            Assignment.is_active == True,
        )
        .first()
    )
    if not assignment or not assignment.sample_file_path:
        raise HTTPException(status_code=404, detail="Namunaviy fayl topilmadi.")
    sample_path = Path(assignment.sample_file_path)
    if not sample_path.exists():
        raise HTTPException(status_code=404, detail="Namunaviy fayl serverda mavjud emas.")
    return FileResponse(
        path=str(sample_path),
        filename=assignment.sample_filename or sample_path.name,
        media_type="application/octet-stream",
    )


@router.post("/assignments/{assignment_id}/submit")
async def submit_assignment(
    assignment_id: int,
    file: UploadFile = File(...),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    assignment = (
        db.query(Assignment)
        .filter(
            Assignment.id == assignment_id,
            Assignment.group_id == student.group_id,
            Assignment.is_active == True,
        )
        .first()
    )
    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Topshiriq topilmadi yoki sizning guruhingizga tegishli emas.",
        )

    # Duplicate protection: if already solved correctly, lock it
    existing_correct = (
        db.query(Submission)
        .filter(
            Submission.student_id == student.id,
            Submission.assignment_id == assignment.id,
            Submission.status == "correct",
        )
        .first()
    )
    if existing_correct:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ushbu topshiriq allaqachon to‘g‘ri bajarilgan va qulflangan.",
        )

    # Deadline check
    if assignment.deadline:
        dl_utc = (
            assignment.deadline
            if assignment.deadline.tzinfo
            else assignment.deadline.replace(tzinfo=timezone.utc)
        )
        if utcnow() > dl_utc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ushbu topshiriqni yuklash muddati (deadline) tugagan.",
            )

    original_name = sanitize_filename(file.filename or "submission.txt")

    # Check extension
    ok_ext, ext_err = validate_extension(original_name, assignment.allowed_extensions)
    if not ok_ext:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=ext_err)

    # Read incrementally and enforce max file size (10 MB)
    try:
        content = await read_upload_limited(file, MAX_UPLOAD_SIZE_BYTES, UPLOAD_CHUNK_SIZE)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fayl hajmi 10 MB dan oshmasligi kerak.",
        )
    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yuklangan fayl bo‘sh. Iltimos, to‘g‘ri fayl tanlang.",
        )

    # Save file safely (no execution permissions)
    stored_name = f"s{student.id}_a{assignment.id}_{uuid.uuid4().hex[:10]}_{original_name}"
    stored_path = SUBMISSIONS_DIR / stored_name

    def _process_uploaded_file():
        stored_path.write_bytes(content)
        f_hash = compute_sha256(content)
        img_dhash = compute_image_dhash(stored_path)
        ext_txt = extract_text_for_plagiarism(stored_path)
        c_hash = compute_content_hash(ext_txt)
        ok, fb = verify_submission(
            file_path=stored_path,
            check_type=assignment.check_type,
            reference_data_json=assignment.reference_data,
        )
        return f_hash, img_dhash, c_hash, ok, fb

    try:
        file_hash, image_dhash, content_hash, is_correct, feedback = await run_in_threadpool(
            _process_uploaded_file
        )
    except Exception:
        stored_path.unlink(missing_ok=True)
        raise

    sub_status = "correct" if is_correct else "wrong"
    score_awarded = 1 if is_correct else 0

    submission = Submission(
        student_id=student.id,
        assignment_id=assignment.id,
        file_path=str(stored_path),
        original_filename=original_name,
        file_hash=file_hash,
        image_dhash=image_dhash,
        content_hash=content_hash,
        is_flagged_duplicate=False,
        status=sub_status,
        score_awarded=score_awarded,
        feedback_message=feedback,
        submitted_at=utcnow(),
    )
    try:
        db.add(submission)
        student.last_active_at = utcnow()
        db.flush()

        # Check if another student submitted an identical file, identical image, or identical content
        alerts = check_and_record_plagiarism(db, submission, student, assignment)
        if alerts:
            submission.feedback_message = (
                f"{submission.feedback_message} (Diqqat: boshqa talaba ishi bilan bir xillik aniqlandi — adminga xabar yuborildi.)"
            )

        new_total_score = recalculate_student_score(db, student.id)
        db.commit()
        db.refresh(submission)
    except Exception:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise

    return {
        "submission_id": submission.id,
        "assignment_id": assignment.id,
        "status": submission.status,
        "score_awarded": submission.score_awarded,
        "feedback_message": submission.feedback_message,
        "is_flagged_duplicate": submission.is_flagged_duplicate,
        "original_filename": submission.original_filename,
        "submitted_at": submission.submitted_at.isoformat(),
        "total_score": new_total_score,
    }
