import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).parent
DATABASE_DIR = BASE_DIR / "instance"


def get_database_path() -> Path:
    custom_path = os.environ.get("CAMPUSFLOW_DB_PATH", "").strip()
    if custom_path:
        path = Path(custom_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    return DATABASE_DIR / "campusflow.db"


def get_connection() -> sqlite3.Connection:
    db_path = get_database_path()
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _ensure_columns(
    connection: sqlite3.Connection,
    table_name: str,
    columns_to_add: list[tuple[str, str]],
) -> None:
    existing = {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    for col_name, col_def in columns_to_add:
        if col_name not in existing:
            connection.execute(
                f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"
            )


def initialize_database() -> None:
    connection = get_connection()

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            university TEXT NOT NULL,
            course TEXT NOT NULL,
            branch TEXT,
            academic_year TEXT,
            interests TEXT
        )
        """
    )

    _ensure_columns(
        connection,
        "students",
        [
            ("email", "TEXT"),
            ("password_hash", "TEXT"),
            ("avatar_filename", "TEXT"),
            ("banner_filename", "TEXT"),
            ("tagline", "TEXT"),
            ("status_badge", "TEXT DEFAULT 'Active Student'"),
            ("github_url", "TEXT"),
            ("linkedin_url", "TEXT"),
            ("target_cpi", "REAL DEFAULT 9.0"),
            ("current_semester", "TEXT DEFAULT 'Semester 2'"),
            ("monthly_budget", "REAL DEFAULT 5000.0"),
            ("currency_symbol", "TEXT DEFAULT '₹'"),
            ("created_at", "TIMESTAMP"),
        ],
    )

    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_students_email
        ON students(email)
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS semesters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            semester_name TEXT NOT NULL,
            academic_year TEXT DEFAULT '',
            start_date TEXT DEFAULT '',
            end_date TEXT DEFAULT '',
            is_current INTEGER NOT NULL DEFAULT 0,
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
            UNIQUE(id, student_id)
        )
        """
    )
    _ensure_columns(
        connection,
        "semesters",
        [
            ("is_current", "INTEGER NOT NULL DEFAULT 0"),
            ("notes", "TEXT DEFAULT ''"),
        ],
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            semester_id INTEGER NOT NULL,
            subject_name TEXT NOT NULL,
            subject_code TEXT,
            credits REAL DEFAULT 0,
            instructor TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
            FOREIGN KEY (semester_id, student_id) REFERENCES semesters(id, student_id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            course_name TEXT NOT NULL,
            credits REAL NOT NULL DEFAULT 3.0,
            grade_points REAL NOT NULL DEFAULT 9.0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )
    _ensure_columns(
        connection,
        "courses",
        [
            ("course_code", "TEXT DEFAULT ''"),
            ("semester_label", "TEXT DEFAULT ''"),
            ("instructor", "TEXT DEFAULT ''"),
            ("status", "TEXT DEFAULT 'Ongoing'"),
            ("is_graded", "INTEGER NOT NULL DEFAULT 1"),
            ("attended_classes", "INTEGER NOT NULL DEFAULT 0"),
            ("total_classes", "INTEGER NOT NULL DEFAULT 0"),
        ],
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'Academic task',
            is_completed INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )
    _ensure_columns(
        connection,
        "tasks",
        [
            ("priority", "TEXT DEFAULT 'Medium'"),
            ("due_date", "TEXT DEFAULT ''"),
            ("notes", "TEXT DEFAULT ''"),
        ],
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS semester_goal_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            is_completed INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS study_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject TEXT DEFAULT 'General Focus',
            duration_minutes INTEGER NOT NULL DEFAULT 25,
            notes TEXT DEFAULT '',
            session_date TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS timetable_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            day_of_week TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            course_name TEXT NOT NULL,
            location TEXT DEFAULT '',
            entry_type TEXT DEFAULT 'Lecture',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS exams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            course_name TEXT DEFAULT '',
            exam_date TEXT NOT NULL,
            exam_time TEXT DEFAULT '',
            venue TEXT DEFAULT '',
            syllabus_notes TEXT DEFAULT '',
            is_completed INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'Notes',
            semester_label TEXT DEFAULT '',
            original_filename TEXT NOT NULL,
            stored_filename TEXT NOT NULL,
            file_size INTEGER NOT NULL DEFAULT 0,
            mime_type TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'Study Note',
            content TEXT NOT NULL,
            is_pinned INTEGER NOT NULL DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS skills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            category TEXT DEFAULT 'Technical',
            proficiency INTEGER NOT NULL DEFAULT 40,
            target_level TEXT DEFAULT 'Advanced',
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            issuer TEXT DEFAULT '',
            category TEXT DEFAULT 'Academic',
            achieved_date TEXT DEFAULT '',
            credential_url TEXT DEFAULT '',
            description TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            project_type TEXT DEFAULT 'Project',
            status TEXT DEFAULT 'In Progress',
            tech_stack TEXT DEFAULT '',
            progress INTEGER NOT NULL DEFAULT 25,
            repo_url TEXT DEFAULT '',
            demo_url TEXT DEFAULT '',
            description TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            role_title TEXT NOT NULL,
            organization TEXT NOT NULL,
            opportunity_type TEXT DEFAULT 'Internship',
            status TEXT DEFAULT 'Saved',
            deadline TEXT DEFAULT '',
            location TEXT DEFAULT '',
            apply_url TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            amount REAL NOT NULL DEFAULT 0,
            entry_type TEXT DEFAULT 'Expense',
            category TEXT DEFAULT 'Food',
            expense_date TEXT NOT NULL,
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
        )
        """
    )

    connection.commit()
    connection.close()
