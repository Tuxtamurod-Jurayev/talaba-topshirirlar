import hashlib
from pathlib import Path
from typing import Optional, List, Tuple

from PIL import Image
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from .models import Submission, Student, Assignment, PlagiarismAlert

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def compute_image_dhash(file_path: Path, hash_size: int = 8) -> Optional[str]:
    """
    Computes a 64-bit perceptual difference hash (dHash) for an image.
    Catches identical images even after resizing, renaming, or Telegram/WhatsApp recompression!
    """
    if file_path.suffix.lower() not in IMAGE_EXTENSIONS:
        return None
    try:
        with Image.open(str(file_path)) as img:
            gray = img.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
            pixels = list(gray.getdata())
            bits = []
            for row in range(hash_size):
                row_start = row * (hash_size + 1)
                for col in range(hash_size):
                    left = pixels[row_start + col]
                    right = pixels[row_start + col + 1]
                    bits.append(1 if left > right else 0)
            val = 0
            for bit in bits:
                val = (val << 1) | bit
            return f"{val:016x}"
    except Exception:
        return None


def hamming_distance_hex(h1: str, h2: str) -> int:
    try:
        return (int(h1, 16) ^ int(h2, 16)).bit_count()
    except Exception:
        return 64


def compute_content_hash(normalized_text: Optional[str]) -> Optional[str]:
    if not normalized_text or len(normalized_text.strip()) < 20:
        return None
    cleaned = " ".join(normalized_text.strip().lower().split())
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()


def check_and_record_plagiarism(
    db: Session,
    submission: Submission,
    student: Student,
    assignment: Assignment,
) -> List[PlagiarismAlert]:
    """
    Compares the newly uploaded submission against ALL other students' submissions
    (especially for the same assignment title/number across groups or same assignment).
    If a duplicate file, perceptually identical image, or identical document content is found,
    creates PlagiarismAlert records for the Admin.
    """
    # Find other students' submissions for assignments with the same ID OR same title (cross-group check!)
    same_title_ids = [
        row[0]
        for row in db.query(Assignment.id).filter(Assignment.title == assignment.title).all()
    ]
    if assignment.id not in same_title_ids:
        same_title_ids.append(assignment.id)

    # Filter candidates in SQL using indexed hash columns to avoid full table scans
    hash_filters = []
    if submission.file_hash:
        hash_filters.append(Submission.file_hash == submission.file_hash)
    if submission.content_hash:
        hash_filters.append(Submission.content_hash == submission.content_hash)

    candidates: List[Submission] = []
    seen_ids: set[int] = set()

    if hash_filters:
        same_task_matches = (
            db.query(Submission)
            .filter(
                Submission.student_id != student.id,
                Submission.assignment_id.in_(same_title_ids),
                or_(*hash_filters),
            )
            .order_by(Submission.submitted_at.asc())
            .all()
        )
        for c in same_task_matches:
            candidates.append(c)
            seen_ids.add(c.id)

    # Check image duplicates across ALL assignments if this submission is an image
    # (prevents reusing someone else's image from another task)
    if submission.image_dhash:
        img_q = db.query(Submission).filter(
            Submission.student_id != student.id,
            Submission.image_dhash.isnot(None),
        )
        if seen_ids:
            img_q = img_q.filter(Submission.id.notin_(seen_ids))
        candidates.extend(img_q.order_by(Submission.submitted_at.asc()).all())

    matched_by_student: dict[int, Tuple[Submission, str, int]] = {}

    for other in candidates:
        match_type = None
        similarity = 0

        # 1. Exact binary match (SHA-256)
        if submission.file_hash and other.file_hash and submission.file_hash == other.file_hash:
            match_type = "exact_file"
            similarity = 100

        # 2. Perceptual image match (dHash Hamming distance <= 5 out of 64 bits -> >=92% identical)
        elif submission.image_dhash and other.image_dhash:
            dist = hamming_distance_hex(submission.image_dhash, other.image_dhash)
            if dist <= 5:
                match_type = "similar_image"
                similarity = round(((64 - dist) / 64) * 100)

        # 3. Same normalized document content hash
        elif submission.content_hash and other.content_hash and submission.content_hash == other.content_hash:
            match_type = "same_content"
            similarity = 100

        if match_type:
            prev = matched_by_student.get(other.student_id)
            if not prev or similarity > prev[2]:
                matched_by_student[other.student_id] = (other, match_type, similarity)

    created_alerts: List[PlagiarismAlert] = []
    if not matched_by_student:
        return created_alerts

    submission.is_flagged_duplicate = True
    s2_name = student.full_name or f"{student.last_name} {student.first_name}"

    match_labels = {
        "exact_file": "aynan bir xil fayl",
        "similar_image": "bir xil rasm",
        "same_content": "bir xil hujjat tarkibi",
    }

    matched_students = {
        s.id: s
        for s in db.query(Student).filter(Student.id.in_(list(matched_by_student.keys()))).all()
    }

    for other_student_id, (other_sub, m_type, sim_pct) in matched_by_student.items():
        other_sub.is_flagged_duplicate = True
        other_student = matched_students.get(other_student_id)
        s1_name = (
            (other_student.full_name or f"{other_student.last_name} {other_student.first_name}")
            if other_student
            else f"Talaba #{other_student_id}"
        )

        # Avoid duplicate alert for same pair (in either order) + assignment
        exists = (
            db.query(PlagiarismAlert.id)
            .filter(
                PlagiarismAlert.assignment_id == assignment.id,
                or_(
                    and_(
                        PlagiarismAlert.student1_id == other_student_id,
                        PlagiarismAlert.student2_id == student.id,
                    ),
                    and_(
                        PlagiarismAlert.student1_id == student.id,
                        PlagiarismAlert.student2_id == other_student_id,
                    ),
                ),
            )
            .first()
        )
        if exists:
            continue

        reason = match_labels.get(m_type, "bir xil javob")
        msg = (
            f"{s1_name} va {s2_name} ning «{assignment.title}» topshiriq javoblari "
            f"bir xil deb aniqlandi ({reason}, {sim_pct}% moslik)."
        )

        alert = PlagiarismAlert(
            assignment_id=assignment.id,
            student1_id=other_student_id,
            student2_id=student.id,
            submission1_id=other_sub.id,
            submission2_id=submission.id,
            match_type=m_type,
            similarity_pct=sim_pct,
            message=msg,
            is_resolved=False,
        )
        db.add(alert)
        created_alerts.append(alert)

    db.flush()
    return created_alerts
