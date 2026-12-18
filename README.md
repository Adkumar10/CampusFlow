# CampusFlow

CampusFlow is a full-stack student productivity and academic workspace built with **Flask**, **SQLite**, and a responsive dark/light HUD interface.

## Included Modules

- **Landing, Auth & Security**: Registration, login, CSRF protection, password hashing, password update, and full JSON data export (`/profile/export`).
- **Profile & Media**: Avatar & cover banner upload/removal, status badge, tagline, validated GitHub/LinkedIn links, currency & monthly budget preferences, and completeness meter.
- **Dashboard Overview**: Live semester stats, CPI target & gap analysis, milestone checklist, academic momentum telemetry, quick task manager, and personalized module recommendations.
- **Academics & CPI**: Semester management, course grades & credits, automatic live CPI & per-semester SPI calculation, target CPI predictor, and per-course class attendance tracker.
- **Semester Vault**: Weekly timetable grid (Monday–Sunday) and upcoming exam countdown tracker.
- **Document Library & Study Notes**: Private authenticated file uploads/downloads (notes, assignments, certificates, lab reports) plus pinned study notes.
- **Skills & Achievements**: Live proficiency sliders (auto-saved) and achievements/certificates log.
- **Projects & Lab**: Project status & progress tracker with repo/demo links and research logs.
- **Productivity & Focus**: Filterable priority task manager, built-in Pomodoro focus timer, and study session logger synced to weekly hours.
- **Career Tracker**: Application pipeline (`Saved`, `Applied`, `Interview`, `Offer`, `Rejected`) for internships, jobs, and scholarships.
- **Expenses & Budget**: Monthly budget progress bar, category breakdown, and expense/income transaction log.

## Run Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Deploy to Production

### Render (One-Click Blueprint)
1. Push this directory to GitHub/GitLab.
2. Create a new **Blueprint** on Render — it automatically reads `render.yaml`, installs dependencies, mounts a persistent disk at `/var/data` for SQLite, generates `CAMPUSFLOW_SECRET_KEY`, and verifies `/health`.

### Railway / Heroku / Custom WSGI
- Uses `Procfile` (`gunicorn app:app --bind 0.0.0.0:${PORT:-5000} --workers 2 --threads 4`).
- Set `CAMPUSFLOW_SECRET_KEY` and `CAMPUSFLOW_SECURE_COOKIES=true` in your environment variables.

### Docker
```bash
docker build -t campusflow .
docker run -p 5000:5000 -e CAMPUSFLOW_SECRET_KEY="your-secret" campusflow
```
