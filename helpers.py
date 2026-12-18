import os
import uuid
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse

from flask import redirect, session, url_for
from werkzeug.utils import secure_filename

from database import get_connection

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
ALLOWED_DOCUMENT_EXTENSIONS = {
    "pdf",
    "doc",
    "docx",
    "ppt",
    "pptx",
    "xls",
    "xlsx",
    "txt",
    "md",
    "csv",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "zip",
}

YEAR_SEMESTER_MAP: dict[str, list[str]] = {
    "1st Year": ["Semester 1", "Semester 2"],
    "2nd Year": ["Semester 3", "Semester 4"],
    "3rd Year": ["Semester 5", "Semester 6"],
    "4th Year": ["Semester 7", "Semester 8"],
    "5th Year": ["Semester 9", "Semester 10"],
}
ALL_SEMESTERS: list[str] = [f"Semester {i}" for i in range(1, 11)]


def semesters_for_year(academic_year: str | None) -> list[str]:
    return YEAR_SEMESTER_MAP.get((academic_year or "").strip(), ALL_SEMESTERS)


def resolve_semester_for_year(academic_year: str | None, requested_semester: str | None) -> str:
    options = semesters_for_year(academic_year)
    cleaned = (requested_semester or "").strip()
    if cleaned in options:
        return cleaned
    if cleaned and (academic_year or "").strip() in ("", "Other"):
        return cleaned
    return options[0]


def today_iso() -> str:
    return date.today().isoformat()


def week_start_iso() -> str:
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    return monday.isoformat()


def current_month_prefix() -> str:
    return date.today().strftime("%Y-%m")


def validate_safe_url(raw_url: str) -> str:
    """Allow only http/https URLs; return empty string if blank or unsafe."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return cleaned
    return ""


def parse_float(raw_value, default: float, min_val: float, max_val: float, decimals: int = 2) -> float:
    try:
        val = float(raw_value)
    except (TypeError, ValueError):
        return default
    return round(max(min_val, min(max_val, val)), decimals)


def parse_int(raw_value, default: int, min_val: int, max_val: int) -> int:
    try:
        val = int(float(raw_value))
    except (TypeError, ValueError):
        return default
    return max(min_val, min(max_val, val))


def save_uploaded_file(file_storage, target_dir: Path, allowed_extensions: set[str]) -> tuple[str | None, str, int]:
    """Validate and save an uploaded file. Returns (stored_name, original_name, size_bytes)."""
    if not file_storage or not file_storage.filename:
        return None, "", 0
    safe_original = secure_filename(file_storage.filename)
    if "." not in safe_original:
        return None, safe_original, 0
    ext = safe_original.rsplit(".", 1)[1].lower()
    if ext not in allowed_extensions:
        return None, safe_original, 0

    target_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid.uuid4().hex}.{ext}"
    dest = target_dir / unique_name
    file_storage.save(dest)
    size_bytes = dest.stat().st_size if dest.exists() else 0
    return unique_name, safe_original, size_bytes


def remove_file_if_exists(target_dir: Path, filename: str | None) -> None:
    if not filename:
        return
    safe_name = Path(filename).name
    path = target_dir / safe_name
    if path.is_file():
        try:
            path.unlink()
        except OSError:
            pass


def format_file_size(num_bytes: int) -> str:
    size = float(max(0, num_bytes or 0))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return "0 B"


def get_current_student():
    student_id = session.get("student_id")
    if not student_id:
        return None
    conn = get_connection()
    student = conn.execute(
        "SELECT * FROM students WHERE id = ?", (student_id,)
    ).fetchone()
    conn.close()
    if student is None:
        session.clear()
        return None
    return student


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("student_id"):
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)

    return wrapped


def compute_cpi_stats(courses: list, target_cpi: float) -> dict:
    graded = [c for c in courses if c["is_graded"]]
    ongoing = [c for c in courses if not c["is_graded"]]

    graded_credits = sum(float(c["credits"] or 0) for c in graded)
    weighted_points = sum(
        float(c["credits"] or 0) * float(c["grade_points"] or 0) for c in graded
    )
    live_cpi = round(weighted_points / graded_credits, 2) if graded_credits > 0 else None
    cpi_gap = round(max(0.0, target_cpi - live_cpi), 2) if live_cpi is not None else None

    ongoing_credits = sum(float(c["credits"] or 0) for c in ongoing)
    required_spi = None
    if ongoing_credits > 0:
        needed_total = target_cpi * (graded_credits + ongoing_credits) - weighted_points
        required_spi = round(needed_total / ongoing_credits, 2)

    semester_map: dict[str, dict[str, float]] = {}
    for c in graded:
        sem = (c["semester_label"] or "Unassigned").strip() or "Unassigned"
        bucket = semester_map.setdefault(sem, {"credits": 0.0, "points": 0.0})
        cr = float(c["credits"] or 0)
        gp = float(c["grade_points"] or 0)
        bucket["credits"] += cr
        bucket["points"] += cr * gp

    semester_spi = [
        {
            "semester": sem,
            "credits": round(vals["credits"], 1),
            "spi": round(vals["points"] / vals["credits"], 2) if vals["credits"] > 0 else 0.0,
        }
        for sem, vals in semester_map.items()
    ]

    return {
        "live_cpi": live_cpi,
        "cpi_gap": cpi_gap,
        "graded_credits": round(graded_credits, 1),
        "ongoing_credits": round(ongoing_credits, 1),
        "required_spi": required_spi,
        "semester_spi": semester_spi,
    }


def get_recommendations(interests: str | None) -> list[dict]:
    modules = [
        {
            "name": "Skills & Learning",
            "description": "Track skills, proficiency levels, certificates and learning goals.",
            "endpoint": "skills",
            "badge": "GROWTH",
            "keywords": ["coding", "programming", "learning", "technology", "design", "languages", "ai", "web"],
        },
        {
            "name": "Projects & Lab",
            "description": "Organise engineering builds, experiments, research logs and repos.",
            "endpoint": "projects",
            "badge": "BUILD",
            "keywords": ["coding", "projects", "sports", "design", "research", "competitions", "art", "science", "lab"],
        },
        {
            "name": "Academics & CPI",
            "description": "Manage semesters, graded courses, attendance and live CPI forecasts.",
            "endpoint": "academics",
            "badge": "ACADEMICS",
            "keywords": ["exams", "gpa", "cpi", "grades", "courses", "study", "science", "engineering"],
        },
        {
            "name": "Career & Opportunities",
            "description": "Track internships, research roles, scholarships and interviews.",
            "endpoint": "career",
            "badge": "CAREER",
            "keywords": ["career", "jobs", "internships", "coding", "business", "management", "placements"],
        },
        {
            "name": "Productivity & Focus",
            "description": "Plan tasks, run Pomodoro focus timers and log daily study hours.",
            "endpoint": "productivity",
            "badge": "FOCUS",
            "keywords": ["sports", "exams", "study", "productivity", "fitness", "time management", "focus"],
        },
        {
            "name": "Document Library",
            "description": "Upload notes, certificates, lab reports and quick study notes.",
            "endpoint": "documents",
            "badge": "VAULT",
            "keywords": ["notes", "documents", "research", "study", "projects", "certificates"],
        },
    ]

    interest_text = (interests or "").lower()
    recommended = [
        module
        for module in modules
        if any(keyword in interest_text for keyword in module["keywords"])
    ]

    if not recommended:
        recommended = [modules[2], modules[5], modules[4], modules[0]]

    return recommended[:4]


def sync_active_semester(connection, student_id: int, semester_name: str, academic_year: str = "") -> None:
    """Set student's current_semester and ensure matching row in semesters is marked is_current=1."""
    cleaned_sem = (semester_name or "").strip() or "Semester 1"
    connection.execute(
        "UPDATE students SET current_semester = ? WHERE id = ?",
        (cleaned_sem, student_id),
    )
    connection.execute(
        "UPDATE semesters SET is_current = 0 WHERE student_id = ?",
        (student_id,),
    )
    existing = connection.execute(
        "SELECT id FROM semesters WHERE student_id = ? AND semester_name = ? ORDER BY id DESC LIMIT 1",
        (student_id, cleaned_sem),
    ).fetchone()
    if existing:
        if academic_year:
            connection.execute(
                "UPDATE semesters SET is_current = 1, academic_year = ? WHERE id = ?",
                (academic_year, existing["id"]),
            )
        else:
            connection.execute(
                "UPDATE semesters SET is_current = 1 WHERE id = ?",
                (existing["id"],),
            )
    else:
        connection.execute(
            """
            INSERT INTO semesters (student_id, semester_name, academic_year, is_current)
            VALUES (?, ?, ?, 1)
            """,
            (student_id, cleaned_sem, academic_year or ""),
        )


def parse_days_until(date_str: str) -> int | None:
    if not date_str:
        return None
    try:
        target = datetime.strptime(date_str, "%Y-%m-%d").date()
        return (target - date.today()).days
    except ValueError:
        return None
