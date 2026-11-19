# Study Companion – Class 9

A Flask + SQLite learning portal with Admin and Student logins.

## Features

- Separate Admin and Student login
- Secure password hashing
- Admin can create student accounts, deactivate/reactivate them and reset passwords
- Subjects and chapter-wise syllabus
- Upload and download study materials
- Daily attendance
- Examination setup and student marks
- Student dashboard showing subjects, syllabus, materials, attendance and marks

## Requirements

- Python 3.10 or newer
- Windows, Linux or macOS

## Run on Windows

Open Command Prompt in this folder:

```bat
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

On first run, the app creates `study.db`, starter subjects, and a default admin account:

- Username: `admin`
- Password: `ChangeMe123!`

Change the default admin password before any real use. The current version provides student password reset but not admin password change. For local testing, set environment variables before first run:

```bat
set ADMIN_USERNAME=youradmin
set ADMIN_PASSWORD=YourStrongPassword123!
set SECRET_KEY=replace-with-a-long-random-secret
python app.py
```

Important: The default admin is created only if there is no admin account in the database. If `study.db` already exists with the seeded admin, changing the environment variables will not change that account. Delete the test database before first production initialization only if it contains no real data.

## Hosting

This project includes a `Procfile` for platforms that support Gunicorn. Set these environment variables in your hosting dashboard:

- `SECRET_KEY`: long, random secret value
- `ADMIN_USERNAME`: initial admin username (used only when database has no admin)
- `ADMIN_PASSWORD`: strong initial admin password (used only when database has no admin)

Start command:

```bash
gunicorn app:app
```

### Important hosting notes

1. SQLite and the `uploads` folder need persistent storage. Some free hosting services erase local files when an instance restarts or redeploys. Use a persistent disk or migrate to PostgreSQL and object storage for reliable public hosting.
2. Do not use Flask's development server for a public website. Use Gunicorn or the hosting provider's recommended production server.
3. Use HTTPS. Do not expose student personal information publicly.
4. Add CSRF protection, admin password-change functionality, backups, audit logs and stronger production security before using real student data.
5. The current app is a starter project, not a fully audited school information system. Use sample records until security and backup arrangements are completed.

## Data storage

- Database: `study.db`
- Uploaded files: `uploads/`

Back up both the database and uploads directory together.
