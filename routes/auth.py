import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from flask import (
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_connection
from helpers import (
    ALL_SEMESTERS,
    ALLOWED_IMAGE_EXTENSIONS,
    YEAR_SEMESTER_MAP,
    get_current_student,
    login_required,
    parse_float,
    remove_file_if_exists,
    resolve_semester_for_year,
    save_uploaded_file,
    semesters_for_year,
    sync_active_semester,
    validate_safe_url,
)


def register_auth_routes(app) -> None:
    profile_upload_dir = Path(app.config["UPLOAD_FOLDER"])

    @app.route("/")
    def home():
        if session.get("student_id"):
            return redirect(url_for("dashboard"))
        return render_template("index.html")

    @app.route("/setup")
    def setup():
        if session.get("student_id"):
            return redirect(url_for("dashboard"))
        return redirect(url_for("register"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if session.get("student_id"):
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            university = request.form.get("university", "").strip()
            course = request.form.get("course", "").strip()
            branch = request.form.get("branch", "").strip()
            academic_year = request.form.get("academic_year", "").strip()
            interests = request.form.get("interests", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            if not all([name, university, course, email, password]):
                flash("Please complete all required fields.")
                return redirect(url_for("register"))

            if len(password) < 8:
                flash("Password must contain at least 8 characters.")
                return redirect(url_for("register"))

            password_hash = generate_password_hash(password)
            initial_semester = resolve_semester_for_year(
                academic_year, request.form.get("current_semester")
            )

            connection = get_connection()
            try:
                cursor = connection.execute(
                    """
                    INSERT INTO students
                    (name, university, course, branch, academic_year,
                     interests, email, password_hash, current_semester)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        name,
                        university,
                        course,
                        branch,
                        academic_year,
                        interests,
                        email,
                        password_hash,
                        initial_semester,
                    ),
                )
                student_id = cursor.lastrowid
                connection.execute(
                    """
                    INSERT INTO semesters (student_id, semester_name, academic_year, is_current)
                    VALUES (?, ?, ?, 1)
                    """,
                    (student_id, initial_semester, academic_year),
                )
                connection.commit()
            except sqlite3.IntegrityError:
                connection.close()
                flash("An account with this email already exists.")
                return redirect(url_for("register"))

            connection.close()
            session.clear()
            session["student_id"] = student_id
            return redirect(url_for("dashboard"))

        return render_template(
            "register.html",
            year_semester_map=YEAR_SEMESTER_MAP,
            all_semesters=ALL_SEMESTERS,
        )

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if session.get("student_id"):
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            connection = get_connection()
            student = connection.execute(
                "SELECT * FROM students WHERE email = ?",
                (email,),
            ).fetchone()
            connection.close()

            if (
                student
                and student["password_hash"]
                and check_password_hash(student["password_hash"], password)
            ):
                session.clear()
                session["student_id"] = student["id"]
                return redirect(url_for("dashboard"))

            flash("Invalid email or password.")

        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        existing = get_current_student()
        if existing is None:
            return redirect(url_for("login"))

        student_id = existing["id"]
        connection = get_connection()

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            university = request.form.get("university", "").strip()
            course = request.form.get("course", "").strip()
            branch = request.form.get("branch", "").strip()
            academic_year = request.form.get("academic_year", "").strip()
            requested_semester = request.form.get("current_semester", "").strip()
            current_semester = resolve_semester_for_year(academic_year, requested_semester)
            interests = request.form.get("interests", "").strip()
            tagline = request.form.get("tagline", "").strip()
            status_badge = request.form.get("status_badge", "Active Student").strip() or "Active Student"
            github_url = validate_safe_url(request.form.get("github_url", ""))
            linkedin_url = validate_safe_url(request.form.get("linkedin_url", ""))
            currency_symbol = (request.form.get("currency_symbol", "₹").strip() or "₹")[:4]
            monthly_budget = parse_float(
                request.form.get("monthly_budget", existing["monthly_budget"] or 5000.0),
                5000.0,
                0.0,
                10000000.0,
                2,
            )

            if not name or not university or not course:
                connection.close()
                flash("Name, university and course are required.")
                return redirect(url_for("profile"))

            avatar_file = request.files.get("avatar")
            banner_file = request.files.get("banner")

            avatar_filename = existing["avatar_filename"]
            banner_filename = existing["banner_filename"]

            if request.form.get("remove_avatar") == "1":
                remove_file_if_exists(profile_upload_dir, avatar_filename)
                avatar_filename = None
            elif avatar_file and avatar_file.filename:
                saved_avatar, _, _ = save_uploaded_file(
                    avatar_file, profile_upload_dir, ALLOWED_IMAGE_EXTENSIONS
                )
                if saved_avatar:
                    remove_file_if_exists(profile_upload_dir, avatar_filename)
                    avatar_filename = saved_avatar
                else:
                    flash("Avatar must be a valid image (PNG, JPG, WEBP, GIF).")

            if request.form.get("remove_banner") == "1":
                remove_file_if_exists(profile_upload_dir, banner_filename)
                banner_filename = None
            elif banner_file and banner_file.filename:
                saved_banner, _, _ = save_uploaded_file(
                    banner_file, profile_upload_dir, ALLOWED_IMAGE_EXTENSIONS
                )
                if saved_banner:
                    remove_file_if_exists(profile_upload_dir, banner_filename)
                    banner_filename = saved_banner
                else:
                    flash("Banner must be a valid image (PNG, JPG, WEBP, GIF).")

            connection.execute(
                """
                UPDATE students
                SET name = ?,
                    university = ?,
                    course = ?,
                    branch = ?,
                    academic_year = ?,
                    current_semester = ?,
                    interests = ?,
                    tagline = ?,
                    status_badge = ?,
                    github_url = ?,
                    linkedin_url = ?,
                    avatar_filename = ?,
                    banner_filename = ?,
                    currency_symbol = ?,
                    monthly_budget = ?
                WHERE id = ?
                """,
                (
                    name,
                    university,
                    course,
                    branch,
                    academic_year,
                    current_semester,
                    interests,
                    tagline,
                    status_badge,
                    github_url,
                    linkedin_url,
                    avatar_filename,
                    banner_filename,
                    currency_symbol,
                    monthly_budget,
                    student_id,
                ),
            )
            sync_active_semester(connection, student_id, current_semester, academic_year)
            connection.commit()
            connection.close()

            flash("Your profile has been updated successfully!")
            return redirect(url_for("profile"))

        summary = {
            "courses": connection.execute(
                "SELECT COUNT(*) FROM courses WHERE student_id = ?", (student_id,)
            ).fetchone()[0],
            "tasks_done": connection.execute(
                "SELECT COUNT(*) FROM tasks WHERE student_id = ? AND is_completed = 1",
                (student_id,),
            ).fetchone()[0],
            "projects": connection.execute(
                "SELECT COUNT(*) FROM projects WHERE student_id = ?", (student_id,)
            ).fetchone()[0],
            "documents": connection.execute(
                "SELECT COUNT(*) FROM documents WHERE student_id = ?", (student_id,)
            ).fetchone()[0],
            "skills": connection.execute(
                "SELECT COUNT(*) FROM skills WHERE student_id = ?", (student_id,)
            ).fetchone()[0],
            "achievements": connection.execute(
                "SELECT COUNT(*) FROM achievements WHERE student_id = ?", (student_id,)
            ).fetchone()[0],
        }
        connection.close()
        return render_template(
            "profile.html",
            student=existing,
            summary=summary,
            semester_options=semesters_for_year(existing["academic_year"]),
            year_semester_map=YEAR_SEMESTER_MAP,
            all_semesters=ALL_SEMESTERS,
        )

    @app.route("/profile/password", methods=["POST"])
    @login_required
    def change_password():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        current_pw = request.form.get("current_password", "")
        new_pw = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")

        if not student["password_hash"] or not check_password_hash(
            student["password_hash"], current_pw
        ):
            flash("Current password is incorrect.")
            return redirect(url_for("profile"))

        if len(new_pw) < 8:
            flash("New password must be at least 8 characters long.")
            return redirect(url_for("profile"))

        if new_pw != confirm_pw:
            flash("New password and confirmation do not match.")
            return redirect(url_for("profile"))

        conn = get_connection()
        conn.execute(
            "UPDATE students SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new_pw), student["id"]),
        )
        conn.commit()
        conn.close()
        flash("Password updated successfully!")
        return redirect(url_for("profile"))

    @app.route("/profile/export")
    @login_required
    def export_data():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        student_id = student["id"]
        conn = get_connection()

        def fetch_rows(table: str) -> list[dict]:
            rows = conn.execute(
                f"SELECT * FROM {table} WHERE student_id = ?", (student_id,)
            ).fetchall()
            return [dict(r) for r in rows]

        profile_dict = dict(student)
        profile_dict.pop("password_hash", None)

        payload = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "profile": profile_dict,
            "semesters": fetch_rows("semesters"),
            "courses": fetch_rows("courses"),
            "semester_goal_tasks": fetch_rows("semester_goal_tasks"),
            "tasks": fetch_rows("tasks"),
            "study_sessions": fetch_rows("study_sessions"),
            "timetable_entries": fetch_rows("timetable_entries"),
            "exams": fetch_rows("exams"),
            "documents": fetch_rows("documents"),
            "notes": fetch_rows("notes"),
            "skills": fetch_rows("skills"),
            "achievements": fetch_rows("achievements"),
            "projects": fetch_rows("projects"),
            "applications": fetch_rows("applications"),
            "expenses": fetch_rows("expenses"),
        }
        conn.close()

        return Response(
            json.dumps(payload, indent=2),
            mimetype="application/json",
            headers={
                "Content-Disposition": "attachment; filename=campusflow-export.json"
            },
        )
