import os
import sqlite3
from functools import wraps
from pathlib import Path
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, abort, send_from_directory)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "study.db"
UPLOAD_DIR = BASE_DIR / "uploads"
ALLOWED_EXTENSIONS = {"pdf", "doc", "docx", "ppt", "pptx", "txt", "png", "jpg", "jpeg"}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-before-hosting")
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20 MB upload limit
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    UPLOAD_DIR.mkdir(exist_ok=True)
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin','student')),
        class_name TEXT DEFAULT '9',
        section TEXT DEFAULT '',
        roll_no TEXT DEFAULT '',
        active INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS subjects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        description TEXT DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS syllabus (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject_id INTEGER NOT NULL,
        chapter TEXT NOT NULL,
        topics TEXT DEFAULT '',
        FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS materials (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT DEFAULT '',
        filename TEXT NOT NULL,
        original_name TEXT NOT NULL,
        FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('Present','Absent','Leave')),
        UNIQUE(student_id, date),
        FOREIGN KEY(student_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        subject_id INTEGER NOT NULL,
        exam_date TEXT DEFAULT '',
        max_marks REAL NOT NULL DEFAULT 100,
        FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS marks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exam_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,
        marks_obtained REAL NOT NULL,
        UNIQUE(exam_id, student_id),
        FOREIGN KEY(exam_id) REFERENCES exams(id) ON DELETE CASCADE,
        FOREIGN KEY(student_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)
    # Seed an initial admin only when there is no admin account.
    admin = conn.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
    if not admin:
        username = os.environ.get("ADMIN_USERNAME", "admin")
        password = os.environ.get("ADMIN_PASSWORD", "ChangeMe123!")
        conn.execute(
            "INSERT INTO users(username,password,full_name,role) VALUES(?,?,?,?)",
            (username, generate_password_hash(password), "Study Companion Admin", "admin")
        )
    # Add starter subjects once, to make first use easier.
    if conn.execute("SELECT COUNT(*) AS n FROM subjects").fetchone()["n"] == 0:
        conn.executemany("INSERT INTO subjects(name,description) VALUES(?,?)", [
            ("English", "Class 9 English"),
            ("Mathematics", "Class 9 Mathematics"),
            ("Science", "Class 9 Science"),
            ("Social Science", "History, Geography, Civics and Economics"),
            ("Hindi", "Class 9 Hindi"),
            ("Computer", "Computer fundamentals")
        ])
    conn.commit()
    conn.close()


def login_required(role=None):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please log in first.", "warning")
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/")
def index():
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))
    if session.get("role") == "student":
        return redirect(url_for("student_dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username=? AND active=1", (username,)
        ).fetchone()
        conn.close()
        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "student_dashboard"))
        flash("Incorrect username or password, or account is inactive.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("login"))


@app.route("/student")
@login_required("student")
def student_dashboard():
    conn = get_db()
    subjects = conn.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    attendance = conn.execute(
        "SELECT status, COUNT(*) AS total FROM attendance WHERE student_id=? GROUP BY status",
        (session["user_id"],)
    ).fetchall()
    marks = conn.execute("""
        SELECT e.title, e.exam_date, e.max_marks, m.marks_obtained, s.name AS subject
        FROM marks m JOIN exams e ON e.id=m.exam_id
        JOIN subjects s ON s.id=e.subject_id
        WHERE m.student_id=? ORDER BY e.exam_date DESC, e.id DESC
    """, (session["user_id"],)).fetchall()
    materials = conn.execute("""
        SELECT m.*, s.name AS subject FROM materials m
        JOIN subjects s ON s.id=m.subject_id ORDER BY m.id DESC
    """).fetchall()
    syllabus = conn.execute("""
        SELECT sy.*, s.name AS subject FROM syllabus sy
        JOIN subjects s ON s.id=sy.subject_id ORDER BY s.name, sy.id
    """).fetchall()
    conn.close()
    return render_template("student_dashboard.html", subjects=subjects,
                           attendance=attendance, marks=marks,
                           materials=materials, syllabus=syllabus)


@app.route("/admin")
@login_required("admin")
def admin_dashboard():
    conn = get_db()
    counts = {
        "students": conn.execute("SELECT COUNT(*) FROM users WHERE role='student' AND active=1").fetchone()[0],
        "subjects": conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0],
        "materials": conn.execute("SELECT COUNT(*) FROM materials").fetchone()[0],
        "exams": conn.execute("SELECT COUNT(*) FROM exams").fetchone()[0],
    }
    students = conn.execute("SELECT * FROM users WHERE role='student' ORDER BY full_name").fetchall()
    subjects = conn.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    conn.close()
    return render_template("admin_dashboard.html", counts=counts, students=students, subjects=subjects)


@app.route("/admin/students", methods=["GET", "POST"])
@login_required("admin")
def students():
    conn = get_db()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        full_name = request.form.get("full_name", "").strip()
        password = request.form.get("password", "")
        if not username or not full_name or len(password) < 8:
            flash("Enter name, username and a password of at least 8 characters.", "danger")
        else:
            try:
                conn.execute("""INSERT INTO users
                    (username,password,full_name,role,class_name,section,roll_no)
                    VALUES(?,?,?,?,?,?,?)""",
                    (username, generate_password_hash(password), full_name, "student",
                     request.form.get("class_name", "9"), request.form.get("section", ""),
                     request.form.get("roll_no", "")))
                conn.commit()
                flash("Student account created.", "success")
            except sqlite3.IntegrityError:
                flash("That username already exists.", "danger")
        conn.close()
        return redirect(url_for("students"))
    rows = conn.execute("SELECT * FROM users WHERE role='student' ORDER BY full_name").fetchall()
    conn.close()
    return render_template("students.html", students=rows)


@app.route("/admin/student/<int:user_id>/toggle", methods=["POST"])
@login_required("admin")
def toggle_student(user_id):
    conn = get_db()
    conn.execute("UPDATE users SET active=CASE active WHEN 1 THEN 0 ELSE 1 END WHERE id=? AND role='student'", (user_id,))
    conn.commit()
    conn.close()
    flash("Student account status updated.", "success")
    return redirect(url_for("students"))


@app.route("/admin/student/<int:user_id>/password", methods=["POST"])
@login_required("admin")
def reset_student_password(user_id):
    new_password = request.form.get("new_password", "")
    if len(new_password) < 8:
        flash("Password must be at least 8 characters.", "danger")
    else:
        conn = get_db()
        conn.execute("UPDATE users SET password=? WHERE id=? AND role='student'",
                     (generate_password_hash(new_password), user_id))
        conn.commit()
        conn.close()
        flash("Student password reset.", "success")
    return redirect(url_for("students"))


@app.route("/admin/subjects", methods=["GET", "POST"])
@login_required("admin")
def manage_subjects():
    conn = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        if name:
            try:
                conn.execute("INSERT INTO subjects(name,description) VALUES(?,?)", (name, description))
                conn.commit()
                flash("Subject added.", "success")
            except sqlite3.IntegrityError:
                flash("Subject already exists.", "danger")
        return redirect(url_for("manage_subjects"))
    subjects = conn.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    conn.close()
    return render_template("subjects.html", subjects=subjects)


@app.route("/admin/syllabus", methods=["GET", "POST"])
@login_required("admin")
def manage_syllabus():
    conn = get_db()
    if request.method == "POST":
        conn.execute("INSERT INTO syllabus(subject_id,chapter,topics) VALUES(?,?,?)",
                     (request.form["subject_id"], request.form["chapter"].strip(),
                      request.form.get("topics", "").strip()))
        conn.commit()
        flash("Syllabus chapter added.", "success")
        return redirect(url_for("manage_syllabus"))
    subjects = conn.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    rows = conn.execute("""SELECT sy.*, s.name AS subject FROM syllabus sy
                           JOIN subjects s ON s.id=sy.subject_id ORDER BY s.name, sy.id""").fetchall()
    conn.close()
    return render_template("syllabus.html", subjects=subjects, rows=rows)


@app.route("/admin/materials", methods=["GET", "POST"])
@login_required("admin")
def manage_materials():
    conn = get_db()
    if request.method == "POST":
        file = request.files.get("file")
        title = request.form.get("title", "").strip()
        if not file or not file.filename or not allowed_file(file.filename) or not title:
            flash("Enter a title and choose an allowed file (PDF, Office document, text or image).", "danger")
        else:
            original = file.filename
            safe = secure_filename(original)
            stored = f"{os.urandom(8).hex()}_{safe}"
            file.save(UPLOAD_DIR / stored)
            conn.execute("""INSERT INTO materials(subject_id,title,description,filename,original_name)
                            VALUES(?,?,?,?,?)""",
                         (request.form["subject_id"], title,
                          request.form.get("description", ""), stored, original))
            conn.commit()
            flash("Study material uploaded.", "success")
        conn.close()
        return redirect(url_for("manage_materials"))
    subjects = conn.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    rows = conn.execute("""SELECT m.*, s.name AS subject FROM materials m
                           JOIN subjects s ON s.id=m.subject_id ORDER BY m.id DESC""").fetchall()
    conn.close()
    return render_template("materials.html", subjects=subjects, materials=rows)


@app.route("/materials/<int:material_id>")
@login_required()
def download_material(material_id):
    conn = get_db()
    material = conn.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
    conn.close()
    if not material:
        abort(404)
    return send_from_directory(UPLOAD_DIR, material["filename"],
                               as_attachment=True, download_name=material["original_name"])


@app.route("/admin/attendance", methods=["GET", "POST"])
@login_required("admin")
def manage_attendance():
    conn = get_db()
    students_list = conn.execute("SELECT * FROM users WHERE role='student' AND active=1 ORDER BY full_name").fetchall()
    if request.method == "POST":
        date = request.form.get("date", "")
        for student in students_list:
            status = request.form.get(f"status_{student['id']}")
            if status in ("Present", "Absent", "Leave"):
                conn.execute("""INSERT INTO attendance(student_id,date,status) VALUES(?,?,?)
                    ON CONFLICT(student_id,date) DO UPDATE SET status=excluded.status""",
                    (student["id"], date, status))
        conn.commit()
        flash("Attendance saved.", "success")
        conn.close()
        return redirect(url_for("manage_attendance"))
    rows = conn.execute("""SELECT a.date, a.status, u.full_name, u.roll_no
                           FROM attendance a JOIN users u ON u.id=a.student_id
                           ORDER BY a.date DESC, u.full_name LIMIT 100""").fetchall()
    conn.close()
    return render_template("attendance.html", students=students_list, rows=rows)


@app.route("/admin/exams", methods=["GET", "POST"])
@login_required("admin")
def manage_exams():
    conn = get_db()
    if request.method == "POST":
        conn.execute("INSERT INTO exams(title,subject_id,exam_date,max_marks) VALUES(?,?,?,?)",
                     (request.form["title"].strip(), request.form["subject_id"],
                      request.form.get("exam_date", ""), float(request.form["max_marks"])))
        conn.commit()
        flash("Examination created.", "success")
        return redirect(url_for("manage_exams"))
    subjects = conn.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    exams = conn.execute("""SELECT e.*, s.name AS subject FROM exams e
                            JOIN subjects s ON s.id=e.subject_id ORDER BY e.id DESC""").fetchall()
    conn.close()
    return render_template("exams.html", subjects=subjects, exams=exams)


@app.route("/admin/exam/<int:exam_id>/marks", methods=["GET", "POST"])
@login_required("admin")
def enter_marks(exam_id):
    conn = get_db()
    exam = conn.execute("""SELECT e.*, s.name AS subject FROM exams e
                           JOIN subjects s ON s.id=e.subject_id WHERE e.id=?""", (exam_id,)).fetchone()
    if not exam:
        conn.close()
        abort(404)
    student_rows = conn.execute("SELECT * FROM users WHERE role='student' AND active=1 ORDER BY full_name").fetchall()
    if request.method == "POST":
        for student in student_rows:
            value = request.form.get(f"marks_{student['id']}", "").strip()
            if value:
                try:
                    score = float(value)
                    if score < 0 or score > exam["max_marks"]:
                        raise ValueError
                    conn.execute("""INSERT INTO marks(exam_id,student_id,marks_obtained) VALUES(?,?,?)
                        ON CONFLICT(exam_id,student_id) DO UPDATE SET marks_obtained=excluded.marks_obtained""",
                        (exam_id, student["id"], score))
                except ValueError:
                    flash(f"Invalid marks entered for {student['full_name']}. Scores must be 0 to {exam['max_marks']}.", "danger")
                    conn.close()
                    return redirect(url_for("enter_marks", exam_id=exam_id))
        conn.commit()
        flash("Marks saved.", "success")
        conn.close()
        return redirect(url_for("manage_exams"))
    existing = {r["student_id"]: r["marks_obtained"] for r in conn.execute(
        "SELECT student_id,marks_obtained FROM marks WHERE exam_id=?", (exam_id,)).fetchall()}
    conn.close()
    return render_template("marks.html", exam=exam, students=student_rows, existing=existing)


@app.errorhandler(403)
def forbidden(_error):
    return render_template("message.html", title="Access denied",
                           message="You do not have permission to view this page."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("message.html", title="Page not found",
                           message="The requested page does not exist."), 404


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
