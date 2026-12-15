from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import verify_password, create_access_token
from ..database import get_db
from ..models import Admin, Group, Student, utcnow
from ..schemas import AdminLoginRequest, StudentLoginRequest
from ..scoring import normalize_name, clean_display_name, recalculate_student_score

router = APIRouter(prefix="/api", tags=["Auth"])


@router.get("/groups")
def list_public_groups(db: Session = Depends(get_db)):
    groups = db.query(Group).order_by(Group.id.asc()).all()
    return [{"id": g.id, "name": g.name, "code": g.code} for g in groups]


@router.post("/auth/admin/login")
def admin_login(body: AdminLoginRequest, db: Session = Depends(get_db)):
    username = body.username.strip()
    admin = db.query(Admin).filter(Admin.username == username).first()
    if not admin or not verify_password(body.password, admin.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login yoki parol noto‘g‘ri!",
        )
    token = create_access_token({"role": "admin", "sub_id": admin.id, "username": admin.username})
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": "admin",
        "user": {"id": admin.id, "username": admin.username},
    }


@router.post("/auth/student/login")
def student_login(body: StudentLoginRequest, db: Session = Depends(get_db)):
    uname = body.username.strip().lower()
    student = db.query(Student).filter(Student.username == uname).first()
    if not student or not verify_password(body.password.strip(), student.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Talaba logini yoki paroli noto‘g‘ri!",
        )

    group = db.query(Group).filter(Group.id == student.group_id).first()
    student.last_active_at = utcnow()
    recalculate_student_score(db, student.id)
    db.commit()
    db.refresh(student)

    token = create_access_token(
        {
            "role": "student",
            "sub_id": student.id,
            "group_id": student.group_id,
        }
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": "student",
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
    }
