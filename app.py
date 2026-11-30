from flask import Flask, request, redirect, url_for, session, flash, render_template_string, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3, os, random, time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "brainbridge.db")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("BRAINBRIDGE_SECRET", "change-this-secret-key")
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024
ALLOWED = {"pdf"}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
          password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'student',
          full_name TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          class_name TEXT DEFAULT '', section TEXT DEFAULT '', roll_no TEXT DEFAULT '', school TEXT DEFAULT '', hobbies TEXT DEFAULT '', about TEXT DEFAULT '', photo TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS subjects(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
          description TEXT DEFAULT '', syllabus_pdf TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS chapters(
          id INTEGER PRIMARY KEY AUTOINCREMENT, subject_id INTEGER NOT NULL,
          title TEXT NOT NULL, content TEXT DEFAULT '', pdf_file TEXT DEFAULT '',
          FOREIGN KEY(subject_id) REFERENCES subjects(id));
        CREATE TABLE IF NOT EXISTS tests(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
          subject_id INTEGER, duration INTEGER DEFAULT 20,
          FOREIGN KEY(subject_id) REFERENCES subjects(id));
        CREATE TABLE IF NOT EXISTS questions(
          id INTEGER PRIMARY KEY AUTOINCREMENT, test_id INTEGER NOT NULL,
          question TEXT NOT NULL, a TEXT NOT NULL, b TEXT NOT NULL,
          c TEXT NOT NULL, d TEXT NOT NULL, answer TEXT NOT NULL,
          explanation TEXT DEFAULT '', FOREIGN KEY(test_id) REFERENCES tests(id));
        CREATE TABLE IF NOT EXISTS attempts(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          test_id INTEGER NOT NULL, score INTEGER NOT NULL, total INTEGER NOT NULL,
          taken_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS attempt_answers(
          id INTEGER PRIMARY KEY AUTOINCREMENT, attempt_id INTEGER NOT NULL,
          question_id INTEGER NOT NULL, selected TEXT, correct TEXT,
          FOREIGN KEY(attempt_id) REFERENCES attempts(id));
        """)
        # Upgrade existing databases safely.
        existing = {row[1] for row in c.execute("PRAGMA table_info(users)").fetchall()}
        for col, typ in [("class_name", "TEXT DEFAULT ''"), ("section", "TEXT DEFAULT ''"), ("roll_no", "TEXT DEFAULT ''"), ("school", "TEXT DEFAULT ''"), ("hobbies", "TEXT DEFAULT ''"), ("about", "TEXT DEFAULT ''"), ("photo", "TEXT DEFAULT ''")]:
            if col not in existing: c.execute(f"ALTER TABLE users ADD COLUMN {col} {typ}")
        if not c.execute("SELECT id FROM users WHERE username='admin'").fetchone():
            c.execute("INSERT INTO users(username,password,role,full_name) VALUES(?,?,?,?)",
                      ("admin", generate_password_hash("admin123"), "admin", "Administrator"))
        # Seed common Class 9 subjects, only if empty
        if c.execute("SELECT COUNT(*) FROM subjects").fetchone()[0] == 0:
            for s in ["Mathematics","Science","English","Hindi","Social Science","Computer / IT"]:
                c.execute("INSERT INTO subjects(name) VALUES(?)", (s,))

init_db()

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Nunito:wght@700;800;900&display=swap');
:root{--ink:#172554;--blue:#3156d3;--violet:#7657df;--mint:#18b6a4;--bg:#f4f7ff;--surface:#fff;--text:#26334b;--muted:#72809a;--line:#e6eaf4;--shadow:0 18px 45px rgba(35,53,105,.10)}
*{box-sizing:border-box}body{margin:0;font-family:Inter,Segoe UI,sans-serif;background:radial-gradient(ellipse at 10% 0%,#e5edff 0,transparent 35%),radial-gradient(ellipse at 95% 15%,#e8e2ff 0,transparent 30%),var(--bg);color:var(--text);min-height:100vh}
header{background:rgba(255,255,255,.85);backdrop-filter:blur(16px);border-bottom:1px solid #e8ecf5;padding:14px clamp(16px,4vw,48px);display:flex;align-items:center;justify-content:space-between;gap:14px;position:sticky;top:0;z-index:5}
.brand{display:flex;align-items:center;gap:11px;color:var(--ink);font-weight:900;font-family:Nunito,Inter,sans-serif;font-size:21px}.brand-mark{width:42px;height:42px;border-radius:14px;display:grid;place-items:center;background:linear-gradient(135deg,#3156d3,#8b5cf6);color:white;box-shadow:0 8px 20px #5264d444;font-size:22px}.brand small{display:block;font:500 11px Inter;color:var(--muted);letter-spacing:.08em}
header nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap}header nav a{color:#45516b;text-decoration:none;font-weight:600;padding:10px 13px;border-radius:12px}header nav a:hover{background:#eef2ff;color:var(--blue)}main{max-width:1240px;margin:28px auto;padding:0 18px}
.card{background:var(--surface);border:1px solid rgba(225,231,243,.9);border-radius:22px;padding:24px;box-shadow:var(--shadow);margin-bottom:18px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:18px}h1,h2,h3{margin:0 0 12px;color:var(--ink);font-family:Nunito,Inter,sans-serif}h1{font-size:clamp(28px,4vw,42px);letter-spacing:-.04em}h2{font-size:25px}p{line-height:1.65}.muted{color:var(--muted)}.pill{background:#eef2ff;padding:6px 11px;border-radius:999px;color:var(--blue);font-size:13px;font-weight:700}
input,select,textarea{width:100%;padding:13px 14px;border:1px solid #dce3f0;background:#fbfcff;border-radius:13px;margin:7px 0 14px;font:inherit;color:var(--text);outline:none}input:focus,select:focus,textarea:focus{border-color:#8194f1;box-shadow:0 0 0 4px #e7ebff}textarea{min-height:110px}label{font-weight:650;font-size:14px}.btn,button{display:inline-flex;align-items:center;justify-content:center;gap:8px;background:linear-gradient(135deg,var(--blue),var(--violet));color:white;border:0;padding:12px 18px;border-radius:13px;cursor:pointer;text-decoration:none;font:700 14px Inter;box-shadow:0 8px 20px #4259cc26;transition:.18s transform,.18s box-shadow}.btn:hover,button:hover{transform:translateY(-2px);box-shadow:0 12px 25px #4259cc33}.btn.secondary,button.secondary{background:#edf1f8;color:#3d4a65;box-shadow:none}.btn.danger,button.danger{background:#e14e64}.flash{background:#fff8df;border:1px solid #f4df9b;padding:13px 16px;border-radius:13px;margin-bottom:14px}.options label{font-weight:400;display:block;padding:10px;background:#f8fafc;border-radius:10px;margin:7px 0}.small{font-size:13px}.content{line-height:1.7;white-space:pre-wrap}.pdf{width:100%;height:75vh;border:1px solid var(--line);border-radius:12px}table{width:100%;border-collapse:collapse;overflow:auto}td,th{text-align:left;padding:12px;border-bottom:1px solid var(--line)}th{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}footer{text-align:center;padding:28px;color:var(--muted)}.hero{overflow:hidden;position:relative;padding:clamp(24px,5vw,60px);border-radius:30px;background:linear-gradient(125deg,#172c67,#3156d3 60%,#7758df);color:white;box-shadow:0 24px 60px #293e8c35}.hero h1{color:#fff;font-size:clamp(32px,5vw,54px);max-width:720px}.hero p{color:#e2e9ff;max-width:620px;font-size:17px}.hero .btn{background:white;color:#3156d3;box-shadow:none}.hero .hero-art{font-size:clamp(80px,14vw,155px);opacity:.95;filter:drop-shadow(0 15px 12px #101d4550)}.hero-layout{display:grid;grid-template-columns:1.5fr .7fr;align-items:center;gap:24px}.feature{display:flex;gap:14px;align-items:flex-start}.feature-icon{width:48px;height:48px;border-radius:16px;background:#eff2ff;display:grid;place-items:center;font-size:23px;flex:none}.auth-card{max-width:680px;margin:20px auto}.form-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 16px}.profile-photo{width:100px;height:100px;object-fit:cover;border-radius:28px;border:4px solid white;box-shadow:var(--shadow)}
@media(max-width:720px){header{align-items:flex-start;flex-direction:column}header nav{width:100%;gap:2px}header nav a{padding:9px}.hero-layout{grid-template-columns:1fr}.hero-art{display:none}.form-grid{grid-template-columns:1fr}.card{padding:18px;border-radius:18px}main{padding:0 12px;margin:18px auto}table{display:block;overflow-x:auto;white-space:nowrap}}
"""
LAYOUT = """
<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }} | BrainBridge</title><style>""" + CSS + """</style></head><body>
<header><a class="brand" href="{{url_for('home')}}"><span class="brand-mark">📚</span><span>BrainBridge<small>LEARN • PRACTICE • EXCEL</small></span></a>
<nav>{% if session.get('user_id') %}<a href="{{ url_for('dashboard') }}">Dashboard</a><a href="{{url_for('profile')}}">My Profile</a>{% if session.get('role')=='admin' %}<a href="{{ url_for('admin') }}">Admin</a>{% endif %}<a href="{{ url_for('logout') }}">Logout</a>{% else %}<a href="{{ url_for('login') }}">Student Login</a><a href="{{url_for('admin_login') }}">Admin Login</a><a href="{{url_for('register') }}">Register</a>{% endif %}</nav></header>
<main>{% with messages=get_flashed_messages() %}{% for msg in messages %}<div class="flash">{{msg}}</div>{% endfor %}{% endwith %}{{ body|safe }}</main><footer>BrainBridge • A brighter way to learn</footer></body></html>
"""
def page(title, body, **context):
    return render_template_string(LAYOUT, title=title, body=render_template_string(body, **context))

def login_required():
    if not session.get("user_id"):
        return False
    return True

def admin_required():
    return session.get("role") == "admin"

@app.route("/")
def home():
    if session.get("user_id"): return redirect(url_for("dashboard"))
    return page("Welcome", """
    <section class="hero"><div class="hero-layout"><div><span class="pill" style="background:#ffffff20;color:white">YOUR LEARNING JOURNEY STARTS HERE</span><h1>Learn something new.<br>Become someone great.</h1><p>Explore your subjects, read your syllabus, practice mock tests and discover the skills that make you unique—all in one student-friendly place.</p><a class="btn" href="{{url_for('register')}}">Create Student Account →</a> <a class="btn secondary" href="{{url_for('login')}}" style="background:#ffffff20;color:white">Student Login</a></div><div class="hero-art">🎓📖</div></div></section>
    <div style="margin:26px 0 14px"><h2>Everything you need to grow</h2><p class="muted">A simple, joyful learning space for every student.</p></div>
    <div class="grid"><div class="card feature"><div class="feature-icon">📚</div><div><h3>Study Library</h3><p class="muted">Subjects, syllabus, chapter notes and PDF resources.</p></div></div><div class="card feature"><div class="feature-icon">🧠</div><div><h3>Mock Tests</h3><p class="muted">Practice questions and learn from instant feedback.</p></div></div><div class="card feature"><div class="feature-icon">🚀</div><div><h3>Track Progress</h3><p class="muted">Celebrate your improvement and build confidence.</p></div></div><div class="card feature"><div class="feature-icon">✨</div><div><h3>Explore Skills</h3><p class="muted">Discover interests like coding, AI and cybersecurity.</p></div></div></div>
    <div class="card" style="text-align:center;background:linear-gradient(120deg,#f0f3ff,#f6f1ff)"><h2>Ready to begin?</h2><p>Students can sign in, while teachers and administrators use their dedicated portal.</p><a class="btn" href="{{url_for('login')}}">Student Login</a> <a class="btn secondary" href="{{url_for('admin_login')}}">Admin Portal</a></div>
    """)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username=request.form.get("username","",).strip()
        fullname=request.form.get("fullname","").strip()
        password=request.form.get("password","")
        class_name=request.form.get("class_name","").strip()
        is_primary=class_name in ["1","2","3","4","5","Primary"]
        photo_name=""
        photo=request.files.get("photo")
        if photo and photo.filename:
            ext=os.path.splitext(photo.filename.lower())[1]
            if ext in {".png",".jpg",".jpeg",".webp"}:
                photo_name=secure_filename(f"profile_{time.time_ns()}{ext}");photo.save(os.path.join(UPLOAD_DIR,photo_name))
        if not username or not fullname or len(password)<6:
            flash("Enter your name, username and a password of at least 6 characters.")
        else:
            try:
                with db() as c:
                    c.execute("INSERT INTO users(username,password,role,full_name,class_name,section,roll_no,school,hobbies,about,photo) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (username,generate_password_hash(password),"student",fullname,class_name,request.form.get("section","").strip(),request.form.get("roll_no","").strip(),request.form.get("school","").strip(),request.form.get("hobbies","").strip(),request.form.get("about","").strip(),photo_name))
                flash("Welcome! Your account is ready. Please log in.");return redirect(url_for("login"))
            except sqlite3.IntegrityError: flash("That username is already taken. Try another one.")
    return page("Student Registration", """
    <div class="card auth-card"><h1>Create your account</h1><p class="muted">Set up your BrainBridge student profile. Primary students can keep registration simple.</p><form method="post" enctype="multipart/form-data">
    <div class="form-grid"><div><label>Student name *</label><input name="fullname" required placeholder="Your full name"></div><div><label>Username *</label><input name="username" required placeholder="Choose a username"></div><div><label>Password (6+ characters) *</label><input type="password" name="password" minlength="6" required></div><div><label>Class</label><select name="class_name" id="classSelect"><option value="">Choose class (optional)</option>{% for n in range(1,13) %}<option value="{{n}}">Class {{n}}</option>{% endfor %}</select></div></div>
    <div id="profileFields"><h3>Student profile (optional)</h3><div class="form-grid"><div><label>Section</label><input name="section" placeholder="A / B / C"></div><div><label>Roll Number</label><input name="roll_no" placeholder="Roll number"></div><div><label>School</label><input name="school" placeholder="School name"></div><div><label>Hobbies / interests</label><input name="hobbies" placeholder="Sports, art, reading…"></div></div><label>Profile picture</label><input type="file" name="photo" accept="image/png,image/jpeg,image/webp"><label>About me</label><textarea name="about" placeholder="Tell us a little about yourself"></textarea></div>
    <button type="submit">Create Account</button> <a class="btn secondary" href="{{url_for('login')}}">Already registered? Login</a></form></div>
    <script>const cs=document.getElementById('classSelect'),pf=document.getElementById('profileFields');function toggle(){pf.style.display=['1','2','3','4','5'].includes(cs.value)?'none':'block'}cs.addEventListener('change',toggle);toggle();</script>
    """)

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        with db() as c: user=c.execute("SELECT * FROM users WHERE username=? AND role='student'",(request.form.get("username"),)).fetchone()
        if user and check_password_hash(user["password"],request.form.get("password","")):
            session.clear();session["user_id"]=user["id"];session["username"]=user["username"];session["role"]=user["role"];session["full_name"]=user["full_name"]
            return redirect(url_for("dashboard"))
        flash("Student username or password is incorrect.")
    return page("Student Login", """<div class="card auth-card"><h1>Student Login 🎒</h1><p class="muted">Welcome back! Continue your learning journey.</p><form method="post"><label>Username</label><input name="username" required autofocus><label>Password</label><input type="password" name="password" required><button>Login to BrainBridge</button></form><p>New student? <a href="{{url_for('register')}}">Create account</a></p></div>""")

@app.route("/admin-login",methods=["GET","POST"])
def admin_login():
    if request.method=="POST":
        with db() as c:user=c.execute("SELECT * FROM users WHERE username=? AND role='admin'",(request.form.get("username"),)).fetchone()
        if user and check_password_hash(user["password"],request.form.get("password","")):
            session.clear();session["user_id"]=user["id"];session["username"]=user["username"];session["role"]=user["role"];session["full_name"]=user["full_name"]
            return redirect(url_for("admin"))
        flash("Administrator credentials are incorrect.")
    return page("Admin Login", """<div class="card auth-card"><h1>Administrator Portal 🔐</h1><p class="muted">Sign in to manage subjects, chapters, tests and student records.</p><form method="post"><label>Admin username</label><input name="username" required><label>Password</label><input type="password" name="password" required><button>Admin Sign In</button></form><p class="muted small">Default admin: admin / admin123 — change the password before deployment.</p></div>""")

@app.route("/profile",methods=["GET","POST"])
def profile():
    if not login_required():return redirect(url_for("login"))
    if admin_required():return redirect(url_for("admin"))
    with db() as c:user=c.execute("SELECT * FROM users WHERE id=?",(session["user_id"],)).fetchone()
    if request.method=="POST":
        fields={k:request.form.get(k,"").strip() for k in ["full_name","class_name","section","roll_no","school","hobbies","about"]}
        photo_name=user["photo"] or "";f=request.files.get("photo")
        if f and f.filename:
            ext=os.path.splitext(f.filename.lower())[1]
            if ext in {".jpg",".jpeg",".png",".webp"}:photo_name=secure_filename(f"profile_{time.time_ns()}{ext}");f.save(os.path.join(UPLOAD_DIR,photo_name))
        with db() as c:c.execute("UPDATE users SET full_name=?,class_name=?,section=?,roll_no=?,school=?,hobbies=?,about=?,photo=? WHERE id=?",(*fields.values(),photo_name,session["user_id"]))
        session["full_name"]=fields["full_name"];flash("Profile updated.");return redirect(url_for("profile"))
    return page("My Profile", """<div class="card auth-card"><h1>My Student Profile</h1>{% if user.photo %}<img class="profile-photo" src="{{url_for('uploaded_file',filename=user.photo)}}">{% endif %}<form method="post" enctype="multipart/form-data"><div class="form-grid"><div><label>Name</label><input name="full_name" value="{{user.full_name or ''}}" required></div><div><label>Class</label><input name="class_name" value="{{user.class_name or ''}}"></div><div><label>Section</label><input name="section" value="{{user.section or ''}}"></div><div><label>Roll No.</label><input name="roll_no" value="{{user.roll_no or ''}}"></div><div><label>School</label><input name="school" value="{{user.school or ''}}"></div><div><label>Hobbies</label><input name="hobbies" value="{{user.hobbies or ''}}"></div></div><label>Change profile photo</label><input type="file" name="photo" accept="image/png,image/jpeg,image/webp"><label>About me</label><textarea name="about">{{user.about or ''}}</textarea><button>Save Profile</button></form></div>""",user=user)

@app.route("/logout")
def logout():
    session.clear();return redirect(url_for("home"))

@app.route("/dashboard")
def dashboard():
    if not login_required(): return redirect(url_for("login"))
    if admin_required(): return redirect(url_for("admin"))
    with db() as c:
        subjects=c.execute("SELECT * FROM subjects ORDER BY name").fetchall()
        tests=c.execute("SELECT t.*,s.name subject FROM tests t LEFT JOIN subjects s ON s.id=t.subject_id ORDER BY t.id DESC").fetchall()
        history=c.execute("""SELECT a.*,t.title FROM attempts a JOIN tests t ON t.id=a.test_id WHERE user_id=? ORDER BY taken_at DESC LIMIT 10""",(session["user_id"],)).fetchall()
    return page("Student Dashboard", """
    <h1>Student Dashboard</h1><p>Welcome, <b>{{session.get('full_name') or session.get('username')}}</b> 👋</p>
    <div class="grid"><div class="card"><h3>📚 Subjects</h3><p>{{subjects|length}} subjects available</p></div><div class="card"><h3>📝 Mock Tests</h3><p>{{tests|length}} tests available</p></div><div class="card"><h3>🏆 Attempts</h3><p>{{history|length}} recent attempts</p></div></div>
    <h2>My Subjects</h2><div class="grid">{% for s in subjects %}<div class="card"><h3>{{s.name}}</h3><p class="muted">{{s.description or 'Study chapters and syllabus materials'}}</p><a class="btn" href="{{url_for('subject',sid=s.id)}}">Open Subject</a></div>{% endfor %}</div>
    <h2>Mock Tests</h2><div class="grid">{% for t in tests %}<div class="card"><h3>{{t.title}}</h3><p>{{t.subject or 'General'}} • {{t.duration}} minutes</p><a class="btn" href="{{url_for('take_test',tid=t.id)}}">Start Test</a></div>{% else %}<p>No tests published yet.</p>{% endfor %}</div>
    <div class="card"><h2>Recent Results</h2>{% if history %}<table><tr><th>Test</th><th>Score</th><th>Date</th></tr>{% for h in history %}<tr><td>{{h.title}}</td><td>{{h.score}} / {{h.total}}</td><td>{{h.taken_at}}</td></tr>{% endfor %}</table>{% else %}<p>No test attempts yet. Try a mock test when one is available.</p>{% endif %}</div>
    """,subjects=subjects,tests=tests,history=history)

@app.route("/subject/<int:sid>")
def subject(sid):
    if not login_required():return redirect(url_for("login"))
    with db() as c:
        s=c.execute("SELECT * FROM subjects WHERE id=?",(sid,)).fetchone()
        chapters=c.execute("SELECT * FROM chapters WHERE subject_id=? ORDER BY id",(sid,)).fetchall()
    if not s:return "Subject not found",404
    return page(s["name"],"""<a href="{{url_for('dashboard')}}">← Dashboard</a><div class="card"><h1>{{s.name}}</h1><p>{{s.description}}</p>{% if s.syllabus_pdf %}<a class="btn secondary" href="{{url_for('read_pdf',filename=s.syllabus_pdf)}}">Read Syllabus PDF</a>{% endif %}</div>
    <h2>Chapters</h2><div class="grid">{% for ch in chapters %}<div class="card"><h3>{{ch.title}}</h3><a class="btn" href="{{url_for('chapter',cid=ch.id)}}">Study Chapter</a>{% if ch.pdf_file %} <a class="btn secondary" href="{{url_for('read_pdf',filename=ch.pdf_file)}}">Read PDF</a>{% endif %}</div>{% else %}<p>Admin has not added chapters yet.</p>{% endfor %}</div>""",s=s,chapters=chapters)

@app.route("/chapter/<int:cid>")
def chapter(cid):
    if not login_required():return redirect(url_for("login"))
    with db() as c:
        ch=c.execute("SELECT ch.*,s.name subject FROM chapters ch JOIN subjects s ON s.id=ch.subject_id WHERE ch.id=?",(cid,)).fetchone()
    if not ch:return "Chapter not found",404
    return page(ch["title"],"""<a href="{{url_for('subject',sid=ch.subject_id)}}">← {{ch.subject}}</a><div class="card"><h1>{{ch.title}}</h1><div class="content">{{ch.content}}</div>{% if ch.pdf_file %}<hr><a class="btn" href="{{url_for('read_pdf',filename=ch.pdf_file)}}">Read attached PDF online</a>{% endif %}</div>""",ch=ch)

@app.route("/pdf/<filename>")
def read_pdf(filename):
    if not login_required():return redirect(url_for("login"))
    return page("PDF Reader", """<div class="card"><h2>Online PDF Reader</h2><iframe class="pdf" src="{{url_for('uploaded_file',filename=filename)}}"></iframe><p><a href="{{url_for('uploaded_file',filename=filename)}}" target="_blank">Open PDF in a new tab</a></p></div>""",filename=filename)

@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR,filename)

@app.route("/test/<int:tid>",methods=["GET","POST"])
def take_test(tid):
    if not login_required():return redirect(url_for("login"))
    with db() as c:
        test=c.execute("SELECT * FROM tests WHERE id=?",(tid,)).fetchone()
        questions=c.execute("SELECT * FROM questions WHERE test_id=?",(tid,)).fetchall()
    if not test or not questions:return "Test unavailable or no questions added.",404
    if request.method=="POST":
        score=0;answers=[]
        for q in questions:
            selected=request.form.get(str(q["id"]),"")
            if selected==q["answer"]:score+=1
            answers.append((q["id"],selected,q["answer"]))
        with db() as c:
            cur=c.execute("INSERT INTO attempts(user_id,test_id,score,total) VALUES(?,?,?,?)",(session["user_id"],tid,score,len(questions)))
            aid=cur.lastrowid
            c.executemany("INSERT INTO attempt_answers(attempt_id,question_id,selected,correct) VALUES(?,?,?,?)",[(aid,*a) for a in answers])
        return redirect(url_for("result",aid=aid))
    shuffled=questions[:];random.shuffle(shuffled)
    return page(test["title"],"""<div class="card"><h1>{{test.title}}</h1><p>Time limit: <span id="timer">{{test.duration}}:00</span> • {{questions|length}} questions</p>
    <form method="post" id="exam">{% for q in questions %}<div class="card"><h3>Q{{loop.index}}. {{q.question}}</h3><div class="options">{% for key,opt in [('a',q.a),('b',q.b),('c',q.c),('d',q.d)] %}<label><input style="width:auto" type="radio" name="{{q.id}}" value="{{key}}"> {{key|upper}}. {{opt}}</label>{% endfor %}</div></div>{% endfor %}<button>Submit Exam</button></form></div>
    <script>let seconds={{test.duration}}*60;const timer=document.getElementById('timer');setInterval(()=>{if(seconds<=0){document.getElementById('exam').submit();return;}seconds--;timer.textContent=Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')},1000);</script>""",test=test,questions=shuffled)

@app.route("/result/<int:aid>")
def result(aid):
    if not login_required():return redirect(url_for("login"))
    with db() as c:
        attempt=c.execute("SELECT a.*,t.title FROM attempts a JOIN tests t ON t.id=a.test_id WHERE a.id=? AND a.user_id=?",(aid,session["user_id"])).fetchone()
        answers=c.execute("""SELECT aa.selected,aa.correct,q.question,q.a,q.b,q.c,q.d,q.explanation FROM attempt_answers aa JOIN questions q ON q.id=aa.question_id WHERE aa.attempt_id=?""",(aid,)).fetchall()
    if not attempt:return "Result not found",404
    percent=round(attempt["score"]/attempt["total"]*100) if attempt["total"] else 0
    return page("Result", """<div class="card"><h1>Test Result: {{attempt.title}}</h1><h2>{{attempt.score}} / {{attempt.total}} ({{percent}}%)</h2><p>{% if percent>=80 %}Excellent work! Keep it up!{% elif percent>=50 %}Good effort. Review the incorrect answers and practice again.{% else %}Keep studying and try again. Every attempt helps you improve.{% endif %}</p><a class="btn" href="{{url_for('dashboard')}}">Dashboard</a></div><h2>Answer Review</h2>{% for a in answers %}<div class="card"><b>{{loop.index}}. {{a.question}}</b><p>Your answer: {{a.selected or 'Not answered'}} • Correct: <b>{{a.correct}}</b></p>{% if a.explanation %}<p>{{a.explanation}}</p>{% endif %}</div>{% endfor %}""",attempt=attempt,answers=answers,percent=percent)

@app.route("/admin",methods=["GET","POST"])
def admin():
    if not login_required():return redirect(url_for("login"))
    if not admin_required():return "Access denied",403
    with db() as c:
        subjects=c.execute("SELECT * FROM subjects ORDER BY name").fetchall()
        tests=c.execute("SELECT t.*,s.name subject,(SELECT COUNT(*) FROM questions q WHERE q.test_id=t.id) qcount FROM tests t LEFT JOIN subjects s ON s.id=t.subject_id ORDER BY t.id DESC").fetchall()
        results=c.execute("""SELECT u.full_name,u.username,t.title,a.score,a.total,a.taken_at FROM attempts a JOIN users u ON u.id=a.user_id JOIN tests t ON t.id=a.test_id ORDER BY a.taken_at DESC""").fetchall()
        chapters=c.execute("SELECT ch.*,s.name subject FROM chapters ch JOIN subjects s ON s.id=ch.subject_id ORDER BY s.name,ch.id").fetchall()
        students=c.execute("SELECT id,username,full_name,class_name,section,roll_no,school,hobbies,created_at FROM users WHERE role='student' ORDER BY id DESC").fetchall()
    return page("Admin Dashboard", """<h1>Admin Dashboard</h1><div class="grid"><div class="card"><h3>Subjects</h3><strong>{{subjects|length}}</strong></div><div class="card"><h3>Chapters</h3><strong>{{chapters|length}}</strong></div><div class="card"><h3>Mock Tests</h3><strong>{{tests|length}}</strong></div><div class="card"><h3>Students</h3><strong>{{students|length}}</strong></div></div>
    <div class="grid"><div class="card"><h2>Add Subject</h2><form method="post" action="{{url_for('add_subject')}}" enctype="multipart/form-data"><label>Subject Name</label><input name="name" required><label>Description</label><textarea name="description"></textarea><label>Syllabus PDF (optional)</label><input type="file" name="syllabus" accept="application/pdf"><button>Add Subject</button></form></div>
    <div class="card"><h2>Add Chapter / Notes</h2><form method="post" action="{{url_for('add_chapter')}}" enctype="multipart/form-data"><label>Subject</label><select name="subject_id">{% for s in subjects %}<option value="{{s.id}}">{{s.name}}</option>{% endfor %}</select><label>Chapter Title</label><input name="title" required><label>Notes / content</label><textarea name="content" placeholder="Type chapter notes here..."></textarea><label>Chapter PDF (optional)</label><input type="file" name="pdf" accept="application/pdf"><button>Add Chapter</button></form></div>
    <div class="card"><h2>Create Mock Test</h2><form method="post" action="{{url_for('add_test')}}"><label>Test title</label><input name="title" required><label>Subject</label><select name="subject_id"><option value="">General test</option>{% for s in subjects %}<option value="{{s.id}}">{{s.name}}</option>{% endfor %}</select><label>Duration (minutes)</label><input type="number" name="duration" value="20" min="1" max="180"><button>Create Test</button></form></div></div>
    <div class="card"><h2>Subjects</h2><table><tr><th>Subject</th><th>Description</th><th>Action</th></tr>{% for s in subjects %}<tr><td>{{s.name}}</td><td>{{s.description}}</td><td><form method="post" action="{{url_for('delete_subject',sid=s.id)}}" onsubmit="return confirm('Delete subject and its chapters?')"><button class="danger">Delete</button></form></td></tr>{% endfor %}</table></div>
    <div class="card"><h2>Chapters</h2><table><tr><th>Subject</th><th>Chapter</th><th>PDF</th><th>Action</th></tr>{% for ch in chapters %}<tr><td>{{ch.subject}}</td><td>{{ch.title}}</td><td>{{'Attached' if ch.pdf_file else '-'}}</td><td><form method="post" action="{{url_for('delete_chapter',cid=ch.id)}}"><button class="danger">Delete</button></form></td></tr>{% endfor %}</table></div>
    <div class="card"><h2>Tests and Questions</h2><table><tr><th>Test</th><th>Subject</th><th>Duration</th><th>Questions</th><th>Manage</th></tr>{% for t in tests %}<tr><td>{{t.title}}</td><td>{{t.subject or 'General'}}</td><td>{{t.duration}} min</td><td>{{t.qcount}}</td><td><a class="btn" href="{{url_for('manage_test',tid=t.id)}}">Add / Manage Questions</a> <form style="display:inline" method="post" action="{{url_for('delete_test',tid=t.id)}}"><button class="danger">Delete</button></form></td></tr>{% endfor %}</table></div>
    <div class="card"><h2>Student Accounts</h2><table><tr><th>Name</th><th>Username</th><th>Class</th><th>Section</th><th>Roll No</th><th>School</th><th>Registered</th></tr>{% for st in students %}<tr><td>{{st.full_name}}</td><td>{{st.username}}</td><td>{{st.class_name or '-'}}</td><td>{{st.section or '-'}}</td><td>{{st.roll_no or '-'}}</td><td>{{st.school or '-'}}</td><td>{{st.created_at}}</td></tr>{% endfor %}</table></div>
    <div class="card"><h2>Exam Results</h2><table><tr><th>Student</th><th>Username</th><th>Test</th><th>Score</th><th>Date</th></tr>{% for r in results %}<tr><td>{{r.full_name}}</td><td>{{r.username}}</td><td>{{r.title}}</td><td>{{r.score}}/{{r.total}}</td><td>{{r.taken_at}}</td></tr>{% endfor %}</table></div>""",subjects=subjects,tests=tests,results=results,chapters=chapters,students=students)

@app.route("/admin/subject/add",methods=["POST"])
def add_subject():
    if not admin_required():return redirect(url_for("login"))
    name=request.form.get("name","").strip()
    if name:
        file=request.files.get("syllabus"); filename=""
        if file and file.filename and file.filename.lower().endswith(".pdf"):
            filename=secure_filename(str(time.time_ns())+"_"+file.filename)
            file.save(os.path.join(UPLOAD_DIR,filename))
        with db() as c:
            try:c.execute("INSERT INTO subjects(name,description,syllabus_pdf) VALUES(?,?,?)",(name,request.form.get("description",""),filename))
            except sqlite3.IntegrityError:flash("Subject already exists.")
    flash("Subject added.")
    return redirect(url_for("admin"))

@app.route("/admin/chapter/add",methods=["POST"])
def add_chapter():
    if not admin_required():return redirect(url_for("login"))
    file=request.files.get("pdf");filename=""
    if file and file.filename and file.filename.lower().endswith(".pdf"):
        filename=secure_filename(str(time.time_ns())+"_"+file.filename);file.save(os.path.join(UPLOAD_DIR,filename))
    with db() as c:c.execute("INSERT INTO chapters(subject_id,title,content,pdf_file) VALUES(?,?,?,?)",(request.form.get("subject_id"),request.form.get("title"),request.form.get("content",""),filename))
    flash("Chapter added.");return redirect(url_for("admin"))

@app.route("/admin/test/add",methods=["POST"])
def add_test():
    if not admin_required():return redirect(url_for("login"))
    sid=request.form.get("subject_id") or None
    with db() as c:c.execute("INSERT INTO tests(title,subject_id,duration) VALUES(?,?,?)",(request.form.get("title"),sid,int(request.form.get("duration",20))))
    flash("Test created. Add questions from the test list.");return redirect(url_for("admin"))

@app.route("/admin/test/<int:tid>",methods=["GET","POST"])
def manage_test(tid):
    if not admin_required():return redirect(url_for("login"))
    with db() as c:
        test=c.execute("SELECT * FROM tests WHERE id=?",(tid,)).fetchone()
        qs=c.execute("SELECT * FROM questions WHERE test_id=?",(tid,)).fetchall()
    if not test:return "Test not found",404
    if request.method=="POST":
        with db() as c:c.execute("INSERT INTO questions(test_id,question,a,b,c,d,answer,explanation) VALUES(?,?,?,?,?,?,?,?)",(tid,request.form["question"],request.form["a"],request.form["b"],request.form["c"],request.form["d"],request.form["answer"],request.form.get("explanation","")))
        flash("Question added.");return redirect(url_for("manage_test",tid=tid))
    return page("Manage Test", """<a href="{{url_for('admin')}}">← Admin</a><div class="card"><h1>{{test.title}}</h1><h2>Add MCQ</h2><form method="post"><label>Question</label><textarea name="question" required></textarea>{% for k in ['a','b','c','d'] %}<label>Option {{k.upper()}}</label><input name="{{k}}" required>{% endfor %}<label>Correct option</label><select name="answer"><option value="a">A</option><option value="b">B</option><option value="c">C</option><option value="d">D</option></select><label>Explanation (optional)</label><textarea name="explanation"></textarea><button>Add Question</button></form></div><div class="card"><h2>Question bank ({{qs|length}})</h2>{% for q in qs %}<div class="card"><b>{{loop.index}}. {{q.question}}</b><p>A. {{q.a}} • B. {{q.b}} • C. {{q.c}} • D. {{q.d}}</p><p>Correct: {{q.answer|upper}}</p><form method="post" action="{{url_for('delete_question',qid=q.id,tid=test.id)}}"><button class="danger">Delete</button></form></div>{% endfor %}</div>""",test=test,qs=qs)

@app.route("/admin/subject/<int:sid>/delete",methods=["POST"])
def delete_subject(sid):
    if not admin_required():return redirect(url_for("login"))
    with db() as c:
        c.execute("DELETE FROM chapters WHERE subject_id=?",(sid,));c.execute("DELETE FROM subjects WHERE id=?",(sid,))
    flash("Subject deleted.");return redirect(url_for("admin"))

@app.route("/admin/chapter/<int:cid>/delete",methods=["POST"])
def delete_chapter(cid):
    if not admin_required():return redirect(url_for("login"))
    with db() as c:c.execute("DELETE FROM chapters WHERE id=?",(cid,))
    flash("Chapter deleted.");return redirect(url_for("admin"))

@app.route("/admin/test/<int:tid>/delete",methods=["POST"])
def delete_test(tid):
    if not admin_required():return redirect(url_for("login"))
    with db() as c:c.execute("DELETE FROM questions WHERE test_id=?",(tid,));c.execute("DELETE FROM tests WHERE id=?",(tid,))
    flash("Test deleted.");return redirect(url_for("admin"))

@app.route("/admin/question/<int:qid>/delete/<int:tid>",methods=["POST"])
def delete_question(qid,tid):
    if not admin_required():return redirect(url_for("login"))
    with db() as c:c.execute("DELETE FROM questions WHERE id=?",(qid,))
    flash("Question deleted.");return redirect(url_for("manage_test",tid=tid))

if __name__=="__main__":
    app.run(debug=True)
