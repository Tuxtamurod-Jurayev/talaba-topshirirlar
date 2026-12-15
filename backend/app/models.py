from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)


class Group(Base):
    __tablename__ = "groups"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    code = Column(String(60), unique=True, nullable=False, index=True)

    students = relationship("Student", back_populates="group", cascade="all, delete-orphan")
    assignments = relationship("Assignment", back_populates="group", cascade="all, delete-orphan")


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    full_name = Column(String(255), nullable=False, default="")
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    initial_password = Column(String(100), nullable=True)
    normalized_first_name = Column(String(100), nullable=False, index=True)
    normalized_last_name = Column(String(100), nullable=False, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True)
    total_score = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_active_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "normalized_first_name",
            "normalized_last_name",
            "group_id",
            name="uq_student_identity_per_group",
        ),
    )

    group = relationship("Group", back_populates="students")
    submissions = relationship("Submission", back_populates="student", cascade="all, delete-orphan")


class Assignment(Base):
    __tablename__ = "assignments"

    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False, default="")
    allowed_extensions = Column(String(255), nullable=False, default=".txt,.py,.html,.js,.csv,.json,.sql,.xlsx,.docx")
    check_type = Column(String(50), nullable=False, default="exact_match")  # exact_match | rule_based | document_check
    reference_data = Column(Text, nullable=False, default="{}")  # JSON string
    sample_file_path = Column(String(500), nullable=True)
    sample_filename = Column(String(255), nullable=True)
    max_score = Column(Integer, default=1, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    deadline = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    group = relationship("Group", back_populates="assignments")
    submissions = relationship("Submission", back_populates="assignment", cascade="all, delete-orphan")


class Submission(Base):
    __tablename__ = "submissions"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    file_path = Column(String(500), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_hash = Column(String(64), nullable=True, index=True)          # SHA-256 exact binary hash
    image_dhash = Column(String(32), nullable=True, index=True)        # 64-bit perceptual image dHash (hex)
    content_hash = Column(String(64), nullable=True, index=True)       # Normalized text/doc content hash
    is_flagged_duplicate = Column(Boolean, default=False, nullable=False)
    status = Column(String(20), nullable=False)  # "correct" | "wrong"
    score_awarded = Column(Integer, default=0, nullable=False)  # 1 or 0
    feedback_message = Column(String(500), nullable=False, default="")
    submitted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    student = relationship("Student", back_populates="submissions")
    assignment = relationship("Assignment", back_populates="submissions")


class PlagiarismAlert(Base):
    __tablename__ = "plagiarism_alerts"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    student1_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    student2_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    submission1_id = Column(Integer, ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False)
    submission2_id = Column(Integer, ForeignKey("submissions.id", ondelete="CASCADE"), nullable=False)
    match_type = Column(String(40), nullable=False)  # "exact_file" | "similar_image" | "same_content"
    similarity_pct = Column(Integer, default=100, nullable=False)
    message = Column(String(500), nullable=False)
    is_resolved = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
