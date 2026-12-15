from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field


class AdminLoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class StudentLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=100)


class GroupOut(BaseModel):
    id: int
    name: str
    code: str
    student_count: int = 0
    assignment_count: int = 0


class GroupUpdateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)


class StudentProfileOut(BaseModel):
    id: int
    first_name: str
    last_name: str
    group_id: int
    group_name: str
    total_score: int
    total_assignments: int
    completed_assignments: int


class SubmissionOut(BaseModel):
    id: int
    assignment_id: int
    assignment_title: Optional[str] = None
    original_filename: str
    status: str  # "correct" | "wrong"
    score_awarded: int
    feedback_message: str
    submitted_at: datetime


class StudentAssignmentOut(BaseModel):
    id: int
    order_index: int
    title: str
    description: str
    allowed_extensions: str
    check_type: str
    max_score: int
    has_sample_file: bool
    sample_filename: Optional[str] = None
    status: str  # "not_submitted" | "correct" | "wrong"
    score_awarded: int
    feedback_message: Optional[str] = None
    last_filename: Optional[str] = None
    last_submitted_at: Optional[datetime] = None


class AdminAssignmentOut(BaseModel):
    id: int
    group_id: int
    group_name: str
    title: str
    description: str
    allowed_extensions: str
    check_type: str
    reference_data: Dict[str, Any]
    has_sample_file: bool
    sample_filename: Optional[str] = None
    max_score: int
    is_active: bool
    created_at: datetime
    submissions_count: int = 0
    correct_count: int = 0


class OverrideSubmissionRequest(BaseModel):
    status: str = Field(..., pattern="^(correct|wrong)$")
    feedback_message: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=4, max_length=120)
