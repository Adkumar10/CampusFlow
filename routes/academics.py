from flask import (
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from database import get_connection
from helpers import (
    compute_cpi_stats,
    current_month_prefix,
    get_current_student,
    get_recommendations,
    login_required,
    parse_days_until,
    parse_float,
    parse_int,
    sync_active_semester,
    week_start_iso,
)

DAYS_ORDER = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


def _redirect_back(default_endpoint: str):
    target = request.form.get("next", "").strip()
    if target.startswith("/") and not target.startswith("//"):
        return redirect(target)
    return redirect(url_for(default_endpoint))


def register_academics_routes(app) -> None:
    @app.route("/dashboard")
    @login_required
    def dashboard():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        student_id = student["id"]
        conn = get_connection()

        tasks = conn.execute(
            "SELECT * FROM tasks WHERE student_id = ? ORDER BY is_completed ASC, id DESC",
            (student_id,),
        ).fetchall()
        goal_tasks = conn.execute(
            """
            SELECT * FROM semester_goal_tasks
            WHERE student_id = ?
            ORDER BY is_completed ASC, id DESC
            """,
            (student_id,),
        ).fetchall()
        courses = conn.execute(
            "SELECT * FROM courses WHERE student_id = ? ORDER BY id DESC",
            (student_id,),
        ).fetchall()
        study_minutes_week = conn.execute(
            """
            SELECT COALESCE(SUM(duration_minutes), 0)
            FROM study_sessions
            WHERE student_id = ? AND session_date >= ?
            """,
            (student_id, week_start_iso()),
        ).fetchone()[0]
        upcoming_exams = conn.execute(
            """
            SELECT * FROM exams
            WHERE student_id = ? AND is_completed = 0
            ORDER BY exam_date ASC
            LIMIT 3
            """,
            (student_id,),
        ).fetchall()
        month_spend = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0)
            FROM expenses
            WHERE student_id = ? AND entry_type = 'Expense' AND expense_date LIKE ?
            """,
            (student_id, f"{current_month_prefix()}%"),
        ).fetchone()[0]
        conn.close()

        target_cpi = float(student["target_cpi"] if student["target_cpi"] is not None else 9.0)
        current_semester_label = student["current_semester"] or "Semester 2"

        cpi_stats = compute_cpi_stats(courses, target_cpi)

        total_goal_tasks = len(goal_tasks)
        completed_goal_tasks = sum(1 for gt in goal_tasks if gt["is_completed"])
        goal_completion_pct = (
            round((completed_goal_tasks / total_goal_tasks) * 100)
            if total_goal_tasks > 0
            else 0
        )

        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t["is_completed"])
        task_pct = round((completed_tasks / total_tasks) * 100) if total_tasks > 0 else 0

        if total_goal_tasks > 0 and total_tasks > 0:
            academic_progress_pct = round((goal_completion_pct * 0.6) + (task_pct * 0.4))
        elif total_goal_tasks > 0:
            academic_progress_pct = goal_completion_pct
        elif total_tasks > 0:
            academic_progress_pct = task_pct
        elif cpi_stats["live_cpi"] is not None:
            academic_progress_pct = min(
                100, round((cpi_stats["live_cpi"] / max(target_cpi, 1.0)) * 100)
            )
        else:
            academic_progress_pct = 0

        weekly_study_hours = round((study_minutes_week or 0) / 60.0, 1)
        active_courses_count = sum(1 for c in courses if c["status"] != "Completed") or len(courses)
        recommendations = get_recommendations(student["interests"])

        return render_template(
            "dashboard.html",
            active_page="overview",
            student=student,
            recommendations=recommendations,
            tasks=tasks,
            goal_tasks=goal_tasks,
            courses=courses,
            active_courses_count=active_courses_count,
            completed_tasks=completed_tasks,
            total_tasks=total_tasks,
            weekly_study_hours=weekly_study_hours,
            target_cpi=target_cpi,
            current_semester_label=current_semester_label,
            live_cpi=cpi_stats["live_cpi"],
            cpi_gap=cpi_stats["cpi_gap"],
            required_spi=cpi_stats["required_spi"],
            total_goal_tasks=total_goal_tasks,
            completed_goal_tasks=completed_goal_tasks,
            goal_completion_pct=goal_completion_pct,
            academic_progress_pct=academic_progress_pct,
            upcoming_exams=[
                {**dict(e), "days_left": parse_days_until(e["exam_date"])}
                for e in upcoming_exams
            ],
            month_spend=round(float(month_spend or 0), 2),
        )

    @app.route("/semester-goal/update", methods=["POST"])
    @login_required
    def update_semester_goal():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        current_semester = request.form.get("current_semester", "Semester 2").strip() or "Semester 2"
        target_cpi = parse_float(request.form.get("target_cpi", 9.0), 9.0, 0.0, 10.0, 2)

        conn = get_connection()
        conn.execute(
            "UPDATE students SET current_semester = ?, target_cpi = ? WHERE id = ?",
            (current_semester, target_cpi, student["id"]),
        )
        sync_active_semester(
            conn, student["id"], current_semester, student["academic_year"] or ""
        )
        conn.commit()
        conn.close()

        flash("Semester target updated!", "goal")
        return _redirect_back("dashboard")

    @app.route("/semester-goal/tasks/add", methods=["POST"])
    @login_required
    def add_semester_goal_task():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()

        if title:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO semester_goal_tasks (student_id, title, description)
                VALUES (?, ?, ?)
                """,
                (student["id"], title, description),
            )
            conn.commit()
            conn.close()
            flash("Milestone added!", "goal")

        return _redirect_back("dashboard")

    @app.route("/semester-goal/tasks/<int:goal_task_id>/toggle", methods=["POST"])
    def toggle_semester_goal_task(goal_task_id):
        student = get_current_student()
        if student is None:
            return jsonify({"error": "Unauthorized"}), 401

        conn = get_connection()
        row = conn.execute(
            "SELECT is_completed FROM semester_goal_tasks WHERE id = ? AND student_id = ?",
            (goal_task_id, student["id"]),
        ).fetchone()

        if not row:
            conn.close()
            return jsonify({"error": "Not found"}), 404

        new_status = 0 if row["is_completed"] else 1
        conn.execute(
            "UPDATE semester_goal_tasks SET is_completed = ? WHERE id = ? AND student_id = ?",
            (new_status, goal_task_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return jsonify({"success": True, "is_completed": new_status})

    @app.route("/semester-goal/tasks/<int:goal_task_id>/delete", methods=["POST"])
    @login_required
    def delete_semester_goal_task(goal_task_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM semester_goal_tasks WHERE id = ? AND student_id = ?",
            (goal_task_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return _redirect_back("dashboard")

    # ------------------------------------------------------------------
    # ACADEMICS MODULE (Semesters, Courses, CPI/SPI, Attendance Tracker)
    # ------------------------------------------------------------------
    @app.route("/academics")
    @login_required
    def academics():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        student_id = student["id"]
        selected_sem = request.args.get("semester", "").strip()

        conn = get_connection()
        semesters = conn.execute(
            "SELECT * FROM semesters WHERE student_id = ? ORDER BY is_current DESC, id DESC",
            (student_id,),
        ).fetchall()
        all_courses = conn.execute(
            "SELECT * FROM courses WHERE student_id = ? ORDER BY id DESC",
            (student_id,),
        ).fetchall()
        conn.close()

        target_cpi = float(student["target_cpi"] if student["target_cpi"] is not None else 9.0)
        cpi_stats = compute_cpi_stats(all_courses, target_cpi)

        filtered_courses = (
            [c for c in all_courses if (c["semester_label"] or "") == selected_sem]
            if selected_sem
            else all_courses
        )

        course_rows = []
        for c in filtered_courses:
            total_cls = int(c["total_classes"] or 0)
            att_cls = int(c["attended_classes"] or 0)
            att_pct = round((att_cls / total_cls) * 100) if total_cls > 0 else None
            course_rows.append({**dict(c), "attendance_pct": att_pct})

        return render_template(
            "academics.html",
            active_page="academics",
            student=student,
            semesters=semesters,
            courses=course_rows,
            selected_sem=selected_sem,
            target_cpi=target_cpi,
            cpi_stats=cpi_stats,
        )

    @app.route("/academics/semesters/add", methods=["POST"])
    @login_required
    def add_semester():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        sem_name = request.form.get("semester_name", "").strip()
        academic_year = request.form.get("academic_year", "").strip()
        start_date = request.form.get("start_date", "").strip()
        end_date = request.form.get("end_date", "").strip()
        notes = request.form.get("notes", "").strip()
        set_current = request.form.get("is_current") == "1"

        if not sem_name:
            flash("Semester name is required.", "academics")
            return redirect(url_for("academics"))

        conn = get_connection()
        if set_current:
            conn.execute(
                "UPDATE semesters SET is_current = 0 WHERE student_id = ?",
                (student["id"],),
            )
            conn.execute(
                "UPDATE students SET current_semester = ? WHERE id = ?",
                (sem_name, student["id"]),
            )
        conn.execute(
            """
            INSERT INTO semesters
            (student_id, semester_name, academic_year, start_date, end_date, is_current, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (student["id"], sem_name, academic_year, start_date, end_date, 1 if set_current else 0, notes),
        )
        conn.commit()
        conn.close()
        flash(f"Semester '{sem_name}' added.", "academics")
        return redirect(url_for("academics"))

    @app.route("/academics/semesters/<int:semester_id>/activate", methods=["POST"])
    @login_required
    def activate_semester(semester_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        sem = conn.execute(
            "SELECT semester_name FROM semesters WHERE id = ? AND student_id = ?",
            (semester_id, student["id"]),
        ).fetchone()
        if sem:
            conn.execute(
                "UPDATE semesters SET is_current = 0 WHERE student_id = ?",
                (student["id"],),
            )
            conn.execute(
                "UPDATE semesters SET is_current = 1 WHERE id = ? AND student_id = ?",
                (semester_id, student["id"]),
            )
            conn.execute(
                "UPDATE students SET current_semester = ? WHERE id = ?",
                (sem["semester_name"], student["id"]),
            )
            conn.commit()
            flash(f"Active semester switched to {sem['semester_name']}.", "academics")
        conn.close()
        return redirect(url_for("academics"))

    @app.route("/academics/semesters/<int:semester_id>/delete", methods=["POST"])
    @login_required
    def delete_semester(semester_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM semesters WHERE id = ? AND student_id = ?",
            (semester_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("academics"))

    @app.route("/courses/add", methods=["POST"])
    @login_required
    def add_course():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        course_name = request.form.get("course_name", "").strip()
        course_code = request.form.get("course_code", "").strip().upper()
        semester_label = (
            request.form.get("semester_label", "").strip()
            or student["current_semester"]
            or "Semester 2"
        )
        instructor = request.form.get("instructor", "").strip()
        status = request.form.get("status", "Completed").strip()
        if status not in {"Ongoing", "Completed"}:
            status = "Completed"
        is_graded = 1 if request.form.get("is_graded", "1") == "1" else 0
        credits = parse_float(request.form.get("credits", 3.0), 3.0, 0.5, 20.0, 1)
        grade_points = parse_float(request.form.get("grade_points", 9.0), 9.0, 0.0, 10.0, 2)

        if course_name:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO courses
                (student_id, course_name, course_code, semester_label, instructor, status, is_graded, credits, grade_points)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    student["id"],
                    course_name,
                    course_code,
                    semester_label,
                    instructor,
                    status,
                    is_graded,
                    credits,
                    grade_points,
                ),
            )
            conn.commit()
            conn.close()
            flash(f"Course '{course_name}' saved.", "academics")

        return _redirect_back("academics")

    @app.route("/courses/<int:course_id>/update", methods=["POST"])
    @login_required
    def update_course(course_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        credits = parse_float(request.form.get("credits", 3.0), 3.0, 0.5, 20.0, 1)
        grade_points = parse_float(request.form.get("grade_points", 9.0), 9.0, 0.0, 10.0, 2)
        status = request.form.get("status", "Completed").strip()
        if status not in {"Ongoing", "Completed"}:
            status = "Completed"
        is_graded = 1 if request.form.get("is_graded") == "1" else 0

        conn = get_connection()
        conn.execute(
            """
            UPDATE courses
            SET credits = ?, grade_points = ?, status = ?, is_graded = ?
            WHERE id = ? AND student_id = ?
            """,
            (credits, grade_points, status, is_graded, course_id, student["id"]),
        )
        conn.commit()
        conn.close()
        flash("Course updated.", "academics")
        return _redirect_back("academics")

    @app.route("/courses/<int:course_id>/attendance", methods=["POST"])
    @login_required
    def update_attendance(course_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        action = request.form.get("action", "present").strip()
        conn = get_connection()
        row = conn.execute(
            "SELECT attended_classes, total_classes FROM courses WHERE id = ? AND student_id = ?",
            (course_id, student["id"]),
        ).fetchone()
        if row:
            attended = int(row["attended_classes"] or 0)
            total = int(row["total_classes"] or 0)
            if action == "present":
                attended += 1
                total += 1
            elif action == "absent":
                total += 1
            elif action == "reset":
                attended = 0
                total = 0
            conn.execute(
                "UPDATE courses SET attended_classes = ?, total_classes = ? WHERE id = ? AND student_id = ?",
                (attended, total, course_id, student["id"]),
            )
            conn.commit()
        conn.close()
        return _redirect_back("academics")

    @app.route("/courses/<int:course_id>/delete", methods=["POST"])
    @login_required
    def delete_course(course_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM courses WHERE id = ? AND student_id = ?",
            (course_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return _redirect_back("academics")

    # ------------------------------------------------------------------
    # SEMESTER VAULT (Weekly Timetable & Exam Countdown Tracker)
    # ------------------------------------------------------------------
    @app.route("/vault")
    @login_required
    def vault():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        student_id = student["id"]
        conn = get_connection()
        timetable = conn.execute(
            """
            SELECT * FROM timetable_entries
            WHERE student_id = ?
            ORDER BY start_time ASC
            """,
            (student_id,),
        ).fetchall()
        exams = conn.execute(
            """
            SELECT * FROM exams
            WHERE student_id = ?
            ORDER BY is_completed ASC, exam_date ASC
            """,
            (student_id,),
        ).fetchall()
        semesters = conn.execute(
            "SELECT * FROM semesters WHERE student_id = ? ORDER BY is_current DESC, id DESC",
            (student_id,),
        ).fetchall()
        conn.close()

        timetable_by_day = {day: [] for day in DAYS_ORDER}
        for row in timetable:
            day = row["day_of_week"]
            if day in timetable_by_day:
                timetable_by_day[day].append(dict(row))

        exam_rows = [
            {**dict(e), "days_left": parse_days_until(e["exam_date"])}
            for e in exams
        ]

        return render_template(
            "vault.html",
            active_page="vault",
            student=student,
            days_order=DAYS_ORDER,
            timetable_by_day=timetable_by_day,
            exams=exam_rows,
            semesters=semesters,
        )

    @app.route("/vault/timetable/add", methods=["POST"])
    @login_required
    def add_timetable_entry():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        day = request.form.get("day_of_week", "Monday").strip()
        if day not in DAYS_ORDER:
            day = "Monday"
        start_time = request.form.get("start_time", "").strip()
        end_time = request.form.get("end_time", "").strip()
        course_name = request.form.get("course_name", "").strip()
        location = request.form.get("location", "").strip()
        entry_type = request.form.get("entry_type", "Lecture").strip() or "Lecture"

        if start_time and end_time and course_name:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO timetable_entries
                (student_id, day_of_week, start_time, end_time, course_name, location, entry_type)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (student["id"], day, start_time, end_time, course_name, location, entry_type),
            )
            conn.commit()
            conn.close()
            flash("Timetable slot added.", "vault")

        return redirect(url_for("vault"))

    @app.route("/vault/timetable/<int:entry_id>/delete", methods=["POST"])
    @login_required
    def delete_timetable_entry(entry_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM timetable_entries WHERE id = ? AND student_id = ?",
            (entry_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("vault"))

    @app.route("/vault/exams/add", methods=["POST"])
    @login_required
    def add_exam():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        title = request.form.get("title", "").strip()
        course_name = request.form.get("course_name", "").strip()
        exam_date = request.form.get("exam_date", "").strip()
        exam_time = request.form.get("exam_time", "").strip()
        venue = request.form.get("venue", "").strip()
        syllabus_notes = request.form.get("syllabus_notes", "").strip()

        if title and exam_date:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO exams
                (student_id, title, course_name, exam_date, exam_time, venue, syllabus_notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (student["id"], title, course_name, exam_date, exam_time, venue, syllabus_notes),
            )
            conn.commit()
            conn.close()
            flash("Exam scheduled in vault.", "vault")

        return redirect(url_for("vault"))

    @app.route("/vault/exams/<int:exam_id>/toggle", methods=["POST"])
    @login_required
    def toggle_exam(exam_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        row = conn.execute(
            "SELECT is_completed FROM exams WHERE id = ? AND student_id = ?",
            (exam_id, student["id"]),
        ).fetchone()
        if row:
            new_val = 0 if row["is_completed"] else 1
            conn.execute(
                "UPDATE exams SET is_completed = ? WHERE id = ? AND student_id = ?",
                (new_val, exam_id, student["id"]),
            )
            conn.commit()
        conn.close()
        return redirect(url_for("vault"))

    @app.route("/vault/exams/<int:exam_id>/delete", methods=["POST"])
    @login_required
    def delete_exam(exam_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM exams WHERE id = ? AND student_id = ?",
            (exam_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("vault"))
