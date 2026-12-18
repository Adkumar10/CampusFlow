import io
import json
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_campusflow.db"
    monkeypatch.setenv("CAMPUSFLOW_DB_PATH", str(db_path))
    monkeypatch.setenv("CAMPUSFLOW_SECRET_KEY", "test-secret-key-for-pytest")

    test_app = create_app()
    test_app.config["TESTING"] = True
    test_app.config["DOCUMENT_UPLOAD_FOLDER"] = str(tmp_path / "docs")
    test_app.config["UPLOAD_FOLDER"] = str(tmp_path / "profile_uploads")

    with test_app.test_client() as c:
        yield c


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, "CSRF token not found in HTML"
    return match.group(1)


def _register_and_login(client, email="alex@uni.edu", password="password123", name="Alex Mercer"):
    page = client.get("/register")
    assert page.status_code == 200
    csrf = _extract_csrf(page.get_data(as_text=True))
    res = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "name": name,
            "email": email,
            "password": password,
            "university": "IIT Campus",
            "course": "B.Tech",
            "branch": "CSE",
            "academic_year": "2nd Year",
            "interests": "coding, research, career",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Welcome back, " + name.encode() in res.data


def test_health_and_landing_page(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.get_json()["status"] == "ok"

    home = client.get("/")
    assert home.status_code == 200
    assert b"Your student life." in home.data
    assert b"Create Free Workspace" in home.data


def test_auth_protection_and_csrf(client):
    # Unauthenticated access redirects to login
    for path in ["/dashboard", "/academics", "/vault", "/documents", "/skills", "/projects", "/productivity", "/career", "/expenses", "/profile"]:
        res = client.get(path)
        assert res.status_code == 302
        assert "/login" in res.headers["Location"]

    # Missing CSRF token is rejected
    res = client.post("/register", data={"email": "x@x.com"})
    assert res.status_code == 400


def test_register_duplicate_and_login_flow(client):
    _register_and_login(client, email="student1@uni.edu")

    # Logout
    dash = client.get("/dashboard").get_data(as_text=True)
    csrf = _extract_csrf(dash)
    out = client.post("/logout", data={"csrf_token": csrf}, follow_redirects=True)
    assert b"Welcome back!" in out.data

    # Duplicate register blocked
    reg_page = client.get("/register").get_data(as_text=True)
    csrf_reg = _extract_csrf(reg_page)
    dup = client.post(
        "/register",
        data={
            "csrf_token": csrf_reg,
            "name": "Other",
            "email": "student1@uni.edu",
            "password": "password123",
            "university": "Uni",
            "course": "CS",
        },
        follow_redirects=True,
    )
    assert b"already exists" in dup.data

    # Login succeeds
    login_page = client.get("/login").get_data(as_text=True)
    csrf_login = _extract_csrf(login_page)
    logged = client.post(
        "/login",
        data={"csrf_token": csrf_login, "email": "student1@uni.edu", "password": "password123"},
        follow_redirects=True,
    )
    assert b"Welcome back, Alex Mercer!" in logged.data


def test_academics_cpi_attendance_and_goal_milestones(client):
    _register_and_login(client)
    dash_html = client.get("/dashboard").get_data(as_text=True)
    csrf = _extract_csrf(dash_html)

    # Update semester goal
    client.post(
        "/semester-goal/update",
        data={"csrf_token": csrf, "current_semester": "Semester 4", "target_cpi": "9.2", "next": "/dashboard"},
    )
    # Add milestone and toggle via AJAX
    client.post(
        "/semester-goal/tasks/add",
        data={"csrf_token": csrf, "title": "Finish OS Lab", "description": "Lab 1-4", "next": "/dashboard"},
    )
    dash_html = client.get("/dashboard").get_data(as_text=True)
    assert "Semester 4" in dash_html
    assert "Finish OS Lab" in dash_html
    m = re.search(r'data-goal-task-id="(\d+)"', dash_html)
    assert m
    goal_id = m.group(1)
    tog = client.post(f"/semester-goal/tasks/{goal_id}/toggle", headers={"X-CSRFToken": csrf})
    assert tog.status_code == 200
    assert tog.get_json()["is_completed"] == 1

    # Add graded courses in Academics and verify CPI math
    client.post(
        "/courses/add",
        data={
            "csrf_token": csrf,
            "course_name": "Algorithms",
            "course_code": "CS301",
            "semester_label": "Semester 4",
            "credits": "4",
            "grade_points": "9.0",
            "status": "Completed",
            "is_graded": "1",
            "next": "/academics",
        },
    )
    client.post(
        "/courses/add",
        data={
            "csrf_token": csrf,
            "course_name": "Databases",
            "course_code": "CS302",
            "semester_label": "Semester 4",
            "credits": "2",
            "grade_points": "7.5",
            "status": "Completed",
            "is_graded": "1",
            "next": "/academics",
        },
    )
    # Weighted CPI = (4*9.0 + 2*7.5)/6 = 51/6 = 8.50
    acad_html = client.get("/academics").get_data(as_text=True)
    assert "8.50" in acad_html
    assert "+0.70" in acad_html  # 9.20 - 8.50

    # Attendance tracking
    course_match = re.search(r'/courses/(\d+)/attendance', acad_html)
    assert course_match
    cid = course_match.group(1)
    client.post(f"/courses/{cid}/attendance", data={"csrf_token": csrf, "action": "present", "next": "/academics"})
    client.post(f"/courses/{cid}/attendance", data={"csrf_token": csrf, "action": "absent", "next": "/academics"})
    acad_after = client.get("/academics").get_data(as_text=True)
    assert "1/2 (50%)" in acad_after


def test_productivity_tasks_and_pomodoro_sessions(client):
    _register_and_login(client)
    prod_html = client.get("/productivity").get_data(as_text=True)
    csrf = _extract_csrf(prod_html)

    client.post(
        "/tasks/add",
        data={"csrf_token": csrf, "title": "Submit Assignment", "category": "Academic task", "priority": "High", "next": "/productivity"},
    )
    prod_html = client.get("/productivity").get_data(as_text=True)
    assert "Submit Assignment" in prod_html
    t_match = re.search(r'data-task-id="(\d+)"', prod_html)
    assert t_match
    tid = t_match.group(1)
    res = client.post(f"/tasks/{tid}/toggle", headers={"X-CSRFToken": csrf})
    assert res.status_code == 200
    assert res.get_json()["is_completed"] == 1

    # Log 90 minutes via JSON Pomodoro endpoint
    sess_res = client.post(
        "/study-sessions/add",
        json={"subject": "Algorithms", "duration_minutes": 90},
        headers={"X-CSRFToken": csrf},
    )
    assert sess_res.status_code == 200
    assert sess_res.get_json()["week_hours"] == 1.5

    dash_html = client.get("/dashboard").get_data(as_text=True)
    assert "1.5" in dash_html


def test_documents_private_access_and_notes(client):
    _register_and_login(client, email="owner@uni.edu")
    docs_html = client.get("/documents").get_data(as_text=True)
    csrf = _extract_csrf(docs_html)

    # Upload a PDF file
    client.post(
        "/documents/upload",
        data={
            "csrf_token": csrf,
            "title": "Lecture 1 Notes",
            "category": "Notes",
            "document": (io.BytesIO(b"%PDF-1.4 sample content"), "lec1.pdf"),
        },
        content_type="multipart/form-data",
    )
    # Save a note
    client.post(
        "/notes/add",
        data={"csrf_token": csrf, "title": "Exam Formula", "content": "E = mc^2"},
    )
    docs_html = client.get("/documents").get_data(as_text=True)
    assert "Lecture 1 Notes" in docs_html
    assert "Exam Formula" in docs_html

    dl_match = re.search(r'/documents/(\d+)/download', docs_html)
    assert dl_match
    doc_id = dl_match.group(1)

    dl = client.get(f"/documents/{doc_id}/download")
    assert dl.status_code == 200
    assert b"%PDF-1.4 sample content" in dl.data

    # Log out and register a second user — verify they CANNOT download user 1's file!
    client.post("/logout", data={"csrf_token": csrf})
    _register_and_login(client, email="intruder@uni.edu", name="Intruder")
    forbidden = client.get(f"/documents/{doc_id}/download")
    assert forbidden.status_code == 404


def test_vault_skills_projects_career_expenses_and_profile_export(client):
    _register_and_login(client)
    csrf = _extract_csrf(client.get("/vault").get_data(as_text=True))

    # Vault
    client.post(
        "/vault/timetable/add",
        data={"csrf_token": csrf, "day_of_week": "Monday", "start_time": "09:00", "end_time": "10:00", "course_name": "Compilers"},
    )
    client.post(
        "/vault/exams/add",
        data={"csrf_token": csrf, "title": "Midterm Exam", "exam_date": "2026-12-20"},
    )
    vault_html = client.get("/vault").get_data(as_text=True)
    assert "Compilers" in vault_html
    assert "Midterm Exam" in vault_html

    # Skills & Achievements
    client.post("/skills/add", data={"csrf_token": csrf, "name": "Python", "proficiency": "80"})
    client.post("/achievements/add", data={"csrf_token": csrf, "title": "Dean List", "credential_url": "javascript:alert(1)"})
    skills_html = client.get("/skills").get_data(as_text=True)
    assert "Python" in skills_html
    assert "Dean List" in skills_html
    assert "javascript:alert(1)" not in skills_html  # Unsafe URL sanitized!

    # Projects
    client.post("/projects/add", data={"csrf_token": csrf, "title": "Neural Planner", "status": "Completed"})
    assert b"Neural Planner" in client.get("/projects").data

    # Career
    client.post("/career/add", data={"csrf_token": csrf, "role_title": "SWE Intern", "organization": "Acme", "status": "Interview"})
    assert b"SWE Intern" in client.get("/career").data

    # Expenses
    client.post("/expenses/budget", data={"csrf_token": csrf, "monthly_budget": "4000", "currency_symbol": "$"})
    client.post("/expenses/add", data={"csrf_token": csrf, "title": "Textbooks", "amount": "250.50", "entry_type": "Expense", "category": "Books & Supplies"})
    exp_html = client.get("/expenses").get_data(as_text=True)
    assert "$250.50" in exp_html
    assert "$3749.50" in exp_html

    # Profile export JSON
    exp = client.get("/profile/export")
    assert exp.status_code == 200
    payload = json.loads(exp.data.decode("utf-8"))
    assert payload["profile"]["email"] == "alex@uni.edu"
    assert "password_hash" not in payload["profile"]
    assert len(payload["projects"]) == 1
    assert len(payload["expenses"]) == 1

    # 404 page
    assert client.get("/nonexistent-route-xyz").status_code == 404


def test_academic_year_and_semester_selection(client):
    # Register in 1st Year, explicitly choosing Semester 2
    reg_html = client.get("/register").get_data(as_text=True)
    csrf = _extract_csrf(reg_html)
    res = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "name": "Sem Tester",
            "email": "sem@uni.edu",
            "password": "password123",
            "university": "IIT Demo",
            "course": "B.Tech",
            "academic_year": "1st Year",
            "current_semester": "Semester 2",
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Semester 2" in res.data

    # Change year in Profile to 2nd Year and choose Semester 4
    prof_html = client.get("/profile").get_data(as_text=True)
    csrf_prof = _extract_csrf(prof_html)
    client.post(
        "/profile",
        data={
            "csrf_token": csrf_prof,
            "name": "Sem Tester",
            "university": "IIT Demo",
            "course": "B.Tech",
            "academic_year": "2nd Year",
            "current_semester": "Semester 4",
        },
        follow_redirects=True,
    )
    dash_html = client.get("/dashboard").get_data(as_text=True)
    assert "Semester 4" in dash_html
    acad_html = client.get("/academics").get_data(as_text=True)
    assert "Semester 4" in acad_html

    # Change year to 3rd Year and pick Semester 6
    client.post(
        "/profile",
        data={
            "csrf_token": csrf_prof,
            "name": "Sem Tester",
            "university": "IIT Demo",
            "course": "B.Tech",
            "academic_year": "3rd Year",
            "current_semester": "Semester 6",
        },
        follow_redirects=True,
    )
    assert b"Semester 6" in client.get("/dashboard").data
