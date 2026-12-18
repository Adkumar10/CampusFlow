from pathlib import Path

from flask import (
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from database import get_connection
from helpers import (
    ALLOWED_DOCUMENT_EXTENSIONS,
    current_month_prefix,
    format_file_size,
    get_current_student,
    login_required,
    parse_float,
    parse_int,
    remove_file_if_exists,
    save_uploaded_file,
    today_iso,
    validate_safe_url,
    week_start_iso,
)


def _redirect_back(default_endpoint: str):
    target = request.form.get("next", "").strip()
    if target.startswith("/") and not target.startswith("//"):
        return redirect(target)
    return redirect(url_for(default_endpoint))


def register_workspace_routes(app) -> None:
    doc_root_dir = Path(app.config["DOCUMENT_UPLOAD_FOLDER"])

    # ------------------------------------------------------------------
    # PRODUCTIVITY & FOCUS TIMER
    # ------------------------------------------------------------------
    @app.route("/productivity")
    @login_required
    def productivity():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        student_id = student["id"]
        status_filter = request.args.get("status", "all").strip()
        priority_filter = request.args.get("priority", "all").strip()
        query = request.args.get("q", "").strip().lower()

        conn = get_connection()
        all_tasks = conn.execute(
            "SELECT * FROM tasks WHERE student_id = ? ORDER BY is_completed ASC, id DESC",
            (student_id,),
        ).fetchall()
        sessions = conn.execute(
            "SELECT * FROM study_sessions WHERE student_id = ? ORDER BY session_date DESC, id DESC LIMIT 25",
            (student_id,),
        ).fetchall()
        week_minutes = conn.execute(
            """
            SELECT COALESCE(SUM(duration_minutes), 0)
            FROM study_sessions
            WHERE student_id = ? AND session_date >= ?
            """,
            (student_id, week_start_iso()),
        ).fetchone()[0]
        total_minutes = conn.execute(
            "SELECT COALESCE(SUM(duration_minutes), 0) FROM study_sessions WHERE student_id = ?",
            (student_id,),
        ).fetchone()[0]
        courses = conn.execute(
            "SELECT course_name FROM courses WHERE student_id = ? ORDER BY course_name ASC",
            (student_id,),
        ).fetchall()
        conn.close()

        filtered = []
        for t in all_tasks:
            if status_filter == "active" and t["is_completed"]:
                continue
            if status_filter == "completed" and not t["is_completed"]:
                continue
            if priority_filter != "all" and (t["priority"] or "Medium") != priority_filter:
                continue
            if query and query not in t["title"].lower() and query not in (t["category"] or "").lower():
                continue
            filtered.append(t)

        completed_count = sum(1 for t in all_tasks if t["is_completed"])
        pending_count = len(all_tasks) - completed_count

        return render_template(
            "productivity.html",
            active_page="productivity",
            student=student,
            tasks=filtered,
            total_tasks=len(all_tasks),
            completed_count=completed_count,
            pending_count=pending_count,
            sessions=sessions,
            week_hours=round((week_minutes or 0) / 60.0, 1),
            total_hours=round((total_minutes or 0) / 60.0, 1),
            course_names=[c["course_name"] for c in courses],
            status_filter=status_filter,
            priority_filter=priority_filter,
            search_query=query,
            today_date=today_iso(),
        )

    @app.route("/tasks/add", methods=["POST"])
    @login_required
    def add_task():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        title = request.form.get("title", "").strip()
        category = request.form.get("category", "Academic task").strip() or "Academic task"
        priority = request.form.get("priority", "Medium").strip()
        if priority not in {"Low", "Medium", "High"}:
            priority = "Medium"
        due_date = request.form.get("due_date", "").strip()
        notes = request.form.get("notes", "").strip()

        if title:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO tasks (student_id, title, category, priority, due_date, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (student["id"], title, category, priority, due_date, notes),
            )
            conn.commit()
            conn.close()
            flash("Task added.", "productivity")

        return _redirect_back("dashboard")

    @app.route("/tasks/<int:task_id>/toggle", methods=["POST"])
    def toggle_task(task_id):
        student = get_current_student()
        if student is None:
            return jsonify({"error": "Unauthorized"}), 401

        conn = get_connection()
        task = conn.execute(
            "SELECT is_completed FROM tasks WHERE id = ? AND student_id = ?",
            (task_id, student["id"]),
        ).fetchone()

        if task:
            new_status = 0 if task["is_completed"] else 1
            conn.execute(
                "UPDATE tasks SET is_completed = ? WHERE id = ? AND student_id = ?",
                (new_status, task_id, student["id"]),
            )
            conn.commit()
            conn.close()
            return jsonify({"success": True, "is_completed": new_status})

        conn.close()
        return jsonify({"error": "Not found"}), 404

    @app.route("/tasks/<int:task_id>/delete", methods=["POST"])
    @login_required
    def delete_task(task_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM tasks WHERE id = ? AND student_id = ?",
            (task_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return _redirect_back("productivity")

    @app.route("/study-sessions/add", methods=["POST"])
    def add_study_session():
        student = get_current_student()
        if student is None:
            if request.is_json:
                return jsonify({"error": "Unauthorized"}), 401
            return redirect(url_for("login"))

        if request.is_json:
            payload = request.get_json(silent=True) or {}
            subject = (payload.get("subject") or "General Focus").strip() or "General Focus"
            duration_minutes = parse_int(payload.get("duration_minutes", 25), 25, 1, 600)
            notes = (payload.get("notes") or "").strip()
            session_date = (payload.get("session_date") or today_iso()).strip() or today_iso()
        else:
            subject = request.form.get("subject", "General Focus").strip() or "General Focus"
            duration_minutes = parse_int(request.form.get("duration_minutes", 25), 25, 1, 600)
            notes = request.form.get("notes", "").strip()
            session_date = request.form.get("session_date", today_iso()).strip() or today_iso()

        conn = get_connection()
        cursor = conn.execute(
            """
            INSERT INTO study_sessions (student_id, subject, duration_minutes, notes, session_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            (student["id"], subject, duration_minutes, notes, session_date),
        )
        session_id = cursor.lastrowid
        conn.commit()
        week_minutes = conn.execute(
            """
            SELECT COALESCE(SUM(duration_minutes), 0)
            FROM study_sessions
            WHERE student_id = ? AND session_date >= ?
            """,
            (student["id"], week_start_iso()),
        ).fetchone()[0]
        conn.close()

        if request.is_json:
            return jsonify(
                {
                    "success": True,
                    "session_id": session_id,
                    "week_hours": round((week_minutes or 0) / 60.0, 1),
                }
            )

        flash(f"Logged {duration_minutes} min focus session for {subject}.", "productivity")
        return redirect(url_for("productivity"))

    @app.route("/study-sessions/<int:session_id>/delete", methods=["POST"])
    @login_required
    def delete_study_session(session_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM study_sessions WHERE id = ? AND student_id = ?",
            (session_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("productivity"))

    # ------------------------------------------------------------------
    # DOCUMENT LIBRARY & STUDY NOTES
    # ------------------------------------------------------------------
    @app.route("/documents")
    @login_required
    def documents():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        student_id = student["id"]
        cat_filter = request.args.get("category", "all").strip()
        search_q = request.args.get("q", "").strip().lower()

        conn = get_connection()
        docs = conn.execute(
            "SELECT * FROM documents WHERE student_id = ? ORDER BY id DESC",
            (student_id,),
        ).fetchall()
        notes = conn.execute(
            "SELECT * FROM notes WHERE student_id = ? ORDER BY is_pinned DESC, id DESC",
            (student_id,),
        ).fetchall()
        conn.close()

        doc_list = []
        for d in docs:
            if cat_filter != "all" and (d["category"] or "") != cat_filter:
                continue
            if search_q and search_q not in d["title"].lower() and search_q not in d["original_filename"].lower():
                continue
            doc_list.append({**dict(d), "size_label": format_file_size(d["file_size"])})

        total_bytes = sum(int(d["file_size"] or 0) for d in docs)

        return render_template(
            "documents.html",
            active_page="documents",
            student=student,
            documents=doc_list,
            notes=notes,
            total_docs=len(docs),
            total_storage=format_file_size(total_bytes),
            cat_filter=cat_filter,
            search_query=search_q,
        )

    @app.route("/documents/upload", methods=["POST"])
    @login_required
    def upload_document():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        file_storage = request.files.get("document")
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "Notes").strip() or "Notes"
        semester_label = (
            request.form.get("semester_label", "").strip()
            or student["current_semester"]
            or "Semester 2"
        )

        user_dir = doc_root_dir / str(student["id"])
        stored_name, original_name, size_bytes = save_uploaded_file(
            file_storage, user_dir, ALLOWED_DOCUMENT_EXTENSIONS
        )

        if not stored_name:
            flash("Please choose a valid file (PDF, Office docs, TXT, MD, CSV, images, ZIP).", "documents")
            return redirect(url_for("documents"))

        doc_title = title or original_name
        mime_type = (file_storage.mimetype or "").strip()

        conn = get_connection()
        conn.execute(
            """
            INSERT INTO documents
            (student_id, title, category, semester_label, original_filename, stored_filename, file_size, mime_type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student["id"],
                doc_title,
                category,
                semester_label,
                original_name,
                stored_name,
                size_bytes,
                mime_type,
            ),
        )
        conn.commit()
        conn.close()
        flash(f"Uploaded '{doc_title}' to your library.", "documents")
        return redirect(url_for("documents"))

    @app.route("/documents/<int:doc_id>/download")
    @login_required
    def download_document(doc_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        doc = conn.execute(
            "SELECT * FROM documents WHERE id = ? AND student_id = ?",
            (doc_id, student["id"]),
        ).fetchone()
        conn.close()

        if doc is None:
            abort(404)

        user_dir = doc_root_dir / str(student["id"])
        file_path = user_dir / Path(doc["stored_filename"]).name
        if not file_path.is_file():
            abort(404)

        return send_from_directory(
            user_dir,
            file_path.name,
            as_attachment=True,
            download_name=doc["original_filename"],
        )

    @app.route("/documents/<int:doc_id>/delete", methods=["POST"])
    @login_required
    def delete_document(doc_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        doc = conn.execute(
            "SELECT stored_filename FROM documents WHERE id = ? AND student_id = ?",
            (doc_id, student["id"]),
        ).fetchone()
        if doc:
            remove_file_if_exists(doc_root_dir / str(student["id"]), doc["stored_filename"])
            conn.execute(
                "DELETE FROM documents WHERE id = ? AND student_id = ?",
                (doc_id, student["id"]),
            )
            conn.commit()
        conn.close()
        return redirect(url_for("documents"))

    @app.route("/notes/add", methods=["POST"])
    @login_required
    def add_note():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        title = request.form.get("title", "").strip()
        category = request.form.get("category", "Study Note").strip() or "Study Note"
        content = request.form.get("content", "").strip()

        if title and content:
            conn = get_connection()
            conn.execute(
                "INSERT INTO notes (student_id, title, category, content) VALUES (?, ?, ?, ?)",
                (student["id"], title, category, content),
            )
            conn.commit()
            conn.close()
            flash("Study note saved.", "documents")

        return redirect(url_for("documents"))

    @app.route("/notes/<int:note_id>/toggle-pin", methods=["POST"])
    @login_required
    def toggle_note_pin(note_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        row = conn.execute(
            "SELECT is_pinned FROM notes WHERE id = ? AND student_id = ?",
            (note_id, student["id"]),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE notes SET is_pinned = ? WHERE id = ? AND student_id = ?",
                (0 if row["is_pinned"] else 1, note_id, student["id"]),
            )
            conn.commit()
        conn.close()
        return redirect(url_for("documents"))

    @app.route("/notes/<int:note_id>/delete", methods=["POST"])
    @login_required
    def delete_note(note_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM notes WHERE id = ? AND student_id = ?",
            (note_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("documents"))

    # ------------------------------------------------------------------
    # SKILLS & ACHIEVEMENTS
    # ------------------------------------------------------------------
    @app.route("/skills")
    @login_required
    def skills():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        student_id = student["id"]
        conn = get_connection()
        skill_rows = conn.execute(
            "SELECT * FROM skills WHERE student_id = ? ORDER BY proficiency DESC, id DESC",
            (student_id,),
        ).fetchall()
        achievement_rows = conn.execute(
            "SELECT * FROM achievements WHERE student_id = ? ORDER BY achieved_date DESC, id DESC",
            (student_id,),
        ).fetchall()
        conn.close()

        avg_prof = (
            round(sum(int(s["proficiency"] or 0) for s in skill_rows) / len(skill_rows))
            if skill_rows
            else 0
        )

        return render_template(
            "skills.html",
            active_page="skills",
            student=student,
            skills=skill_rows,
            achievements=achievement_rows,
            avg_proficiency=avg_prof,
        )

    @app.route("/skills/add", methods=["POST"])
    @login_required
    def add_skill():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        name = request.form.get("name", "").strip()
        category = request.form.get("category", "Technical").strip() or "Technical"
        proficiency = parse_int(request.form.get("proficiency", 40), 40, 0, 100)
        target_level = request.form.get("target_level", "Advanced").strip() or "Advanced"
        notes = request.form.get("notes", "").strip()

        if name:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO skills (student_id, name, category, proficiency, target_level, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (student["id"], name, category, proficiency, target_level, notes),
            )
            conn.commit()
            conn.close()
            flash(f"Skill '{name}' added.", "skills")

        return redirect(url_for("skills"))

    @app.route("/skills/<int:skill_id>/update", methods=["POST"])
    def update_skill(skill_id):
        student = get_current_student()
        if student is None:
            if request.is_json:
                return jsonify({"error": "Unauthorized"}), 401
            return redirect(url_for("login"))

        if request.is_json:
            payload = request.get_json(silent=True) or {}
            proficiency = parse_int(payload.get("proficiency", 50), 50, 0, 100)
        else:
            proficiency = parse_int(request.form.get("proficiency", 50), 50, 0, 100)

        conn = get_connection()
        conn.execute(
            "UPDATE skills SET proficiency = ? WHERE id = ? AND student_id = ?",
            (proficiency, skill_id, student["id"]),
        )
        conn.commit()
        conn.close()

        if request.is_json:
            return jsonify({"success": True, "proficiency": proficiency})
        return redirect(url_for("skills"))

    @app.route("/skills/<int:skill_id>/delete", methods=["POST"])
    @login_required
    def delete_skill(skill_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM skills WHERE id = ? AND student_id = ?",
            (skill_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("skills"))

    @app.route("/achievements/add", methods=["POST"])
    @login_required
    def add_achievement():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        title = request.form.get("title", "").strip()
        issuer = request.form.get("issuer", "").strip()
        category = request.form.get("category", "Academic").strip() or "Academic"
        achieved_date = request.form.get("achieved_date", "").strip()
        credential_url = validate_safe_url(request.form.get("credential_url", ""))
        description = request.form.get("description", "").strip()

        if title:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO achievements
                (student_id, title, issuer, category, achieved_date, credential_url, description)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (student["id"], title, issuer, category, achieved_date, credential_url, description),
            )
            conn.commit()
            conn.close()
            flash(f"Achievement '{title}' recorded.", "skills")

        return redirect(url_for("skills"))

    @app.route("/achievements/<int:achievement_id>/delete", methods=["POST"])
    @login_required
    def delete_achievement(achievement_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM achievements WHERE id = ? AND student_id = ?",
            (achievement_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("skills"))

    # ------------------------------------------------------------------
    # PROJECTS & LAB RESEARCH
    # ------------------------------------------------------------------
    @app.route("/projects")
    @login_required
    def projects():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        status_filter = request.args.get("status", "all").strip()
        conn = get_connection()
        rows = conn.execute(
            "SELECT * FROM projects WHERE student_id = ? ORDER BY id DESC",
            (student["id"],),
        ).fetchall()
        conn.close()

        filtered = [
            p for p in rows if status_filter == "all" or (p["status"] or "") == status_filter
        ]

        return render_template(
            "projects.html",
            active_page="projects",
            student=student,
            projects=filtered,
            total_projects=len(rows),
            completed_projects=sum(1 for p in rows if p["status"] == "Completed"),
            status_filter=status_filter,
        )

    @app.route("/projects/add", methods=["POST"])
    @login_required
    def add_project():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        title = request.form.get("title", "").strip()
        project_type = request.form.get("project_type", "Project").strip() or "Project"
        status = request.form.get("status", "In Progress").strip()
        if status not in {"Idea", "In Progress", "Testing", "Completed"}:
            status = "In Progress"
        tech_stack = request.form.get("tech_stack", "").strip()
        progress = parse_int(request.form.get("progress", 25), 25, 0, 100)
        if status == "Completed":
            progress = 100
        repo_url = validate_safe_url(request.form.get("repo_url", ""))
        demo_url = validate_safe_url(request.form.get("demo_url", ""))
        description = request.form.get("description", "").strip()

        if title:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO projects
                (student_id, title, project_type, status, tech_stack, progress, repo_url, demo_url, description)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    student["id"],
                    title,
                    project_type,
                    status,
                    tech_stack,
                    progress,
                    repo_url,
                    demo_url,
                    description,
                ),
            )
            conn.commit()
            conn.close()
            flash(f"Project '{title}' added.", "projects")

        return redirect(url_for("projects"))

    @app.route("/projects/<int:project_id>/update", methods=["POST"])
    @login_required
    def update_project(project_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        status = request.form.get("status", "In Progress").strip()
        if status not in {"Idea", "In Progress", "Testing", "Completed"}:
            status = "In Progress"
        progress = parse_int(request.form.get("progress", 50), 50, 0, 100)
        if status == "Completed":
            progress = 100

        conn = get_connection()
        conn.execute(
            "UPDATE projects SET status = ?, progress = ? WHERE id = ? AND student_id = ?",
            (status, progress, project_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("projects"))

    @app.route("/projects/<int:project_id>/delete", methods=["POST"])
    @login_required
    def delete_project(project_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM projects WHERE id = ? AND student_id = ?",
            (project_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("projects"))

    # ------------------------------------------------------------------
    # CAREER & OPPORTUNITIES
    # ------------------------------------------------------------------
    @app.route("/career")
    @login_required
    def career():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        status_filter = request.args.get("status", "all").strip()
        conn = get_connection()
        rows = conn.execute(
            "SELECT * FROM applications WHERE student_id = ? ORDER BY id DESC",
            (student["id"],),
        ).fetchall()
        conn.close()

        statuses = ["Saved", "Applied", "Interview", "Offer", "Rejected"]
        counts = {s: sum(1 for r in rows if r["status"] == s) for s in statuses}
        filtered = [
            r for r in rows if status_filter == "all" or r["status"] == status_filter
        ]

        return render_template(
            "career.html",
            active_page="career",
            student=student,
            applications=filtered,
            statuses=statuses,
            counts=counts,
            total_apps=len(rows),
            status_filter=status_filter,
        )

    @app.route("/career/add", methods=["POST"])
    @login_required
    def add_application():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        role_title = request.form.get("role_title", "").strip()
        organization = request.form.get("organization", "").strip()
        opportunity_type = request.form.get("opportunity_type", "Internship").strip() or "Internship"
        status = request.form.get("status", "Saved").strip()
        if status not in {"Saved", "Applied", "Interview", "Offer", "Rejected"}:
            status = "Saved"
        deadline = request.form.get("deadline", "").strip()
        location = request.form.get("location", "").strip()
        apply_url = validate_safe_url(request.form.get("apply_url", ""))
        notes = request.form.get("notes", "").strip()

        if role_title and organization:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO applications
                (student_id, role_title, organization, opportunity_type, status, deadline, location, apply_url, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    student["id"],
                    role_title,
                    organization,
                    opportunity_type,
                    status,
                    deadline,
                    location,
                    apply_url,
                    notes,
                ),
            )
            conn.commit()
            conn.close()
            flash(f"Added '{role_title}' at {organization}.", "career")

        return redirect(url_for("career"))

    @app.route("/career/<int:app_id>/status", methods=["POST"])
    @login_required
    def update_application_status(app_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        status = request.form.get("status", "Saved").strip()
        if status not in {"Saved", "Applied", "Interview", "Offer", "Rejected"}:
            status = "Saved"

        conn = get_connection()
        conn.execute(
            "UPDATE applications SET status = ? WHERE id = ? AND student_id = ?",
            (status, app_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("career"))

    @app.route("/career/<int:app_id>/delete", methods=["POST"])
    @login_required
    def delete_application(app_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM applications WHERE id = ? AND student_id = ?",
            (app_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("career"))

    # ------------------------------------------------------------------
    # EXPENSES & BUDGET TRACKER
    # ------------------------------------------------------------------
    @app.route("/expenses")
    @login_required
    def expenses():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        student_id = student["id"]
        selected_month = request.args.get("month", current_month_prefix()).strip() or current_month_prefix()
        cat_filter = request.args.get("category", "all").strip()

        conn = get_connection()
        all_rows = conn.execute(
            "SELECT * FROM expenses WHERE student_id = ? ORDER BY expense_date DESC, id DESC",
            (student_id,),
        ).fetchall()
        conn.close()

        month_rows = [r for r in all_rows if (r["expense_date"] or "").startswith(selected_month)]
        total_expense = round(
            sum(float(r["amount"] or 0) for r in month_rows if r["entry_type"] == "Expense"),
            2,
        )
        total_income = round(
            sum(float(r["amount"] or 0) for r in month_rows if r["entry_type"] == "Income"),
            2,
        )

        budget = float(student["monthly_budget"] if student["monthly_budget"] is not None else 5000.0)
        currency = student["currency_symbol"] or "₹"
        remaining = round(budget - total_expense, 2)
        budget_pct = min(100, round((total_expense / budget) * 100)) if budget > 0 else 0

        cat_totals: dict[str, float] = {}
        for r in month_rows:
            if r["entry_type"] == "Expense":
                cat = r["category"] or "Other"
                cat_totals[cat] = round(cat_totals.get(cat, 0.0) + float(r["amount"] or 0), 2)

        category_breakdown = sorted(
            [
                {
                    "category": k,
                    "amount": v,
                    "pct": round((v / total_expense) * 100) if total_expense > 0 else 0,
                }
                for k, v in cat_totals.items()
            ],
            key=lambda x: x["amount"],
            reverse=True,
        )

        filtered = [
            r
            for r in month_rows
            if cat_filter == "all" or (r["category"] or "") == cat_filter
        ]

        return render_template(
            "expenses.html",
            active_page="expenses",
            student=student,
            entries=filtered,
            selected_month=selected_month,
            cat_filter=cat_filter,
            total_expense=total_expense,
            total_income=total_income,
            budget=budget,
            remaining=remaining,
            budget_pct=budget_pct,
            currency=currency,
            category_breakdown=category_breakdown,
            today_date=today_iso(),
        )

    @app.route("/expenses/budget", methods=["POST"])
    @login_required
    def update_budget():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        budget = parse_float(request.form.get("monthly_budget", 5000.0), 5000.0, 0.0, 10000000.0, 2)
        currency = (request.form.get("currency_symbol", "₹").strip() or "₹")[:4]

        conn = get_connection()
        conn.execute(
            "UPDATE students SET monthly_budget = ?, currency_symbol = ? WHERE id = ?",
            (budget, currency, student["id"]),
        )
        conn.commit()
        conn.close()
        flash("Monthly budget updated.", "expenses")
        return redirect(url_for("expenses"))

    @app.route("/expenses/add", methods=["POST"])
    @login_required
    def add_expense():
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        title = request.form.get("title", "").strip()
        amount = parse_float(request.form.get("amount", 0), 0.0, 0.01, 10000000.0, 2)
        entry_type = request.form.get("entry_type", "Expense").strip()
        if entry_type not in {"Expense", "Income"}:
            entry_type = "Expense"
        category = request.form.get("category", "Food").strip() or "Food"
        expense_date = request.form.get("expense_date", today_iso()).strip() or today_iso()
        notes = request.form.get("notes", "").strip()

        if title and amount > 0:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO expenses
                (student_id, title, amount, entry_type, category, expense_date, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (student["id"], title, amount, entry_type, category, expense_date, notes),
            )
            conn.commit()
            conn.close()
            flash(f"Recorded {entry_type.lower()}: {title}.", "expenses")

        return redirect(url_for("expenses"))

    @app.route("/expenses/<int:expense_id>/delete", methods=["POST"])
    @login_required
    def delete_expense(expense_id):
        student = get_current_student()
        if student is None:
            return redirect(url_for("login"))

        conn = get_connection()
        conn.execute(
            "DELETE FROM expenses WHERE id = ? AND student_id = ?",
            (expense_id, student["id"]),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("expenses"))
