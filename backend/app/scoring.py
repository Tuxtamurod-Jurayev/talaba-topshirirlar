from sqlalchemy import func
from sqlalchemy.orm import Session
from .models import Student, Submission, Assignment


def recalculate_student_score(db: Session, student_id: int) -> int:
    """
    Guarantees duplicate-proof scoring:
    Each distinct assignment where the student has at least one 'correct' submission awards 1 point (or max_score=1).
    """
    correct_assignment_ids = (
        db.query(Submission.assignment_id)
        .filter(Submission.student_id == student_id, Submission.status == "correct")
        .distinct()
        .all()
    )
    total = len(correct_assignment_ids)
    student = db.query(Student).filter(Student.id == student_id).first()
    if student:
        student.total_score = total
        db.flush()
    return total


def normalize_name(value: str) -> str:
    return " ".join(value.strip().split()).lower()


def clean_display_name(value: str) -> str:
    return " ".join(value.strip().split())
