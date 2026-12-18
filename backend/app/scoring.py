from sqlalchemy import func
from sqlalchemy.orm import Session
from .models import Student, Submission, Assignment


def recalculate_student_score(db: Session, student_id: int) -> int:
    """
    Guarantees duplicate-proof scoring:
    Each distinct existing assignment where the student has at least one 'correct' submission awards 1 point.
    """
    total = (
        db.query(func.count(func.distinct(Submission.assignment_id)))
        .join(Assignment, Submission.assignment_id == Assignment.id)
        .filter(Submission.student_id == student_id, Submission.status == "correct")
        .scalar()
        or 0
    )
    student = db.query(Student).filter(Student.id == student_id).first()
    if student and student.total_score != total:
        student.total_score = total
        db.flush()
    return total


def normalize_name(value: str) -> str:
    return " ".join(value.strip().split()).lower()


def clean_display_name(value: str) -> str:
    return " ".join(value.strip().split())
