
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
import sqlite3
import secrets
import re
import os
from pathlib import Path
from datetime import datetime
from contextlib import contextmanager
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-eventsync-secret-key")

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "eventsync.db"


@contextmanager
def get_db():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def current_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please log in to continue.", "error")
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("index"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS workshops (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                capacity INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS participants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                code TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_id INTEGER NOT NULL,
                workshop_id INTEGER NOT NULL,
                registered_at TEXT NOT NULL,
                UNIQUE(participant_id, workshop_id),
                FOREIGN KEY(participant_id) REFERENCES participants(id),
                FOREIGN KEY(workshop_id) REFERENCES workshops(id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_id INTEGER NOT NULL,
                workshop_id INTEGER NOT NULL,
                checked_in_at TEXT NOT NULL,
                UNIQUE(participant_id, workshop_id),
                FOREIGN KEY(participant_id) REFERENCES participants(id),
                FOREIGN KEY(workshop_id) REFERENCES workshops(id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                participant_id INTEGER,
                workshop_id INTEGER,
                action TEXT NOT NULL,
                details TEXT,
                created_at TEXT NOT NULL
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('admin', 'organizer', 'participant')),
                created_at TEXT NOT NULL
            )
        """)

        workshop_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(workshops)").fetchall()
        }

        if "created_by" not in workshop_columns:
            db.execute("ALTER TABLE workshops ADD COLUMN created_by INTEGER")

        count = db.execute("SELECT COUNT(*) FROM workshops").fetchone()[0]

        if count == 0:
            events = [
                ("College Symposium", "A platform for technical presentations and knowledge sharing.", 100),
                ("Inter College Hackathon", "Build innovative solutions with your team.", 50),
                ("College Tech Fest", "Explore technology, creativity and innovation.", 150),
                ("Guest Lecture", "Learn from industry experts and professionals.", 80)
            ]

            for title, description, capacity in events:
                db.execute("""
                    INSERT INTO workshops (title, description, capacity, created_at)
                    VALUES (?, ?, ?, ?)
                """, (title, description, capacity, current_time()))

        db.execute("""
            UPDATE workshops
            SET title = 'College Symposium',
                description = 'A platform for technical presentations and knowledge sharing.',
                capacity = 100
            WHERE title = 'Python & Flask Workshop'
            AND NOT EXISTS (
                SELECT 1 FROM registrations
                WHERE registrations.workshop_id = workshops.id
            )
            AND NOT EXISTS (
                SELECT 1 FROM attendance
                WHERE attendance.workshop_id = workshops.id
            )
        """)


def dashboard_data(user_id=None, role=None):
    with get_db() as db:
        query = """
            SELECT w.*,
                COUNT(DISTINCT r.id) AS registered_count,
                COUNT(DISTINCT a.id) AS checked_in_count
            FROM workshops w
            LEFT JOIN registrations r ON r.workshop_id = w.id
            LEFT JOIN attendance a ON a.workshop_id = w.id
        """

        params = []

        if role == "organizer":
            query += " WHERE w.created_by = ?"
            params.append(user_id)

        query += " GROUP BY w.id ORDER BY w.id DESC"

        rows = db.execute(query, params).fetchall()
        return [dict(row) for row in rows]


@app.route("/")
def index():
    return render_template("index.html", workshops=dashboard_data())


@app.route("/setup-admin", methods=["GET", "POST"])
def setup_admin():
    with get_db() as db:
        admin_exists = db.execute(
            "SELECT id FROM users WHERE role = 'admin' LIMIT 1"
        ).fetchone()

    if admin_exists:
        flash("The administrator account has already been created. Please log in.", "info")
        return redirect(url_for("login"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password or not confirm_password:
            flash("Please complete all fields.", "error")
            return render_template("setup_admin.html")

        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Enter a valid email address.", "error")
            return render_template("setup_admin.html")

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return render_template("setup_admin.html")

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("setup_admin.html")

        with get_db() as db:
            admin_exists = db.execute(
                "SELECT id FROM users WHERE role = 'admin' LIMIT 1"
            ).fetchone()

            if admin_exists:
                flash("The administrator account has already been created.", "error")
                return redirect(url_for("login"))

            db.execute("""
                INSERT INTO users (name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, 'admin', ?)
            """, (name, email, generate_password_hash(password), current_time()))

        flash("Administrator account created. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("setup_admin.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Enter your email and password.", "error")
            return render_template("login.html")

        with get_db() as db:
            user = db.execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchone()

        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "error")
            return render_template("login.html")

        session.clear()
        session["user_id"] = user["id"]
        session["name"] = user["name"]
        session["email"] = user["email"]
        session["role"] = user["role"]

        flash("Welcome back!", "success")
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.route("/dashboard")
@login_required
def dashboard():
    role = session.get("role")

    if role == "admin":
        return redirect(url_for("admin_dashboard"))

    if role == "organizer":
        return redirect(url_for("organizer_dashboard"))

    if role == "participant":
        return redirect(url_for("participant_dashboard"))

    return redirect(url_for("index"))

@app.route("/participant")
@login_required
@role_required("participant")
def participant_dashboard():
    with get_db() as db:
        registrations = db.execute("""
            SELECT
                r.workshop_id,
                w.title,
                w.description,
                r.registered_at,
                a.checked_in_at
            FROM registrations r
            JOIN participants p ON p.id = r.participant_id
            JOIN workshops w ON w.id = r.workshop_id
            LEFT JOIN attendance a
                ON a.participant_id = r.participant_id
                AND a.workshop_id = r.workshop_id
            WHERE p.email = ?
            ORDER BY r.registered_at DESC
        """, (session.get("email"),)).fetchall()

    return render_template(
        "participant_dashboard.html",
        registrations=registrations
    )

       


@app.route("/admin")
@role_required("admin")
def admin_dashboard():
    with get_db() as db:
        organizers = db.execute("""
            SELECT id, name, email, created_at
            FROM users
            WHERE role = 'organizer'
            ORDER BY id DESC
        """).fetchall()

        counts = {
            "events": db.execute("SELECT COUNT(*) FROM workshops").fetchone()[0],
            "participants": db.execute("SELECT COUNT(*) FROM participants").fetchone()[0],
            "organizers": db.execute(
                "SELECT COUNT(*) FROM users WHERE role = 'organizer'"
            ).fetchone()[0]
        }

    return render_template(
        "admin_dashboard.html",
        workshops=dashboard_data(),
        organizers=organizers,
        counts=counts
    )


@app.route("/admin/organizers", methods=["POST"])
@role_required("admin")
def create_organizer():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not name or not email or not password:
        flash("Complete all organizer fields.", "error")
        return redirect(url_for("admin_dashboard"))

    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        flash("Enter a valid organizer email address.", "error")
        return redirect(url_for("admin_dashboard"))

    if len(password) < 8:
        flash("Organizer password must contain at least 8 characters.", "error")
        return redirect(url_for("admin_dashboard"))

    try:
        with get_db() as db:
            db.execute("""
                INSERT INTO users (name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, 'organizer', ?)
            """, (name, email, generate_password_hash(password), current_time()))

    except sqlite3.IntegrityError:
        flash("An account with that email already exists.", "error")
        return redirect(url_for("admin_dashboard"))

    flash("Organizer account created successfully.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/organizer")
@login_required
@role_required("organizer")
def organizer_dashboard():
    workshops = dashboard_data(session["user_id"], "organizer")

    counts = {
        "workshops": len(workshops),
        "participants": sum(w["registered_count"] for w in workshops),
        "attendance": sum(w["checked_in_count"] for w in workshops)
    }

    return render_template(
        "organizer_dashboard.html",
        workshops=workshops,
        counts=counts
    )


@app.route("/workshops", methods=["POST"])
@login_required
def create_workshop():
    if session.get("role") not in ("admin", "organizer"):
        flash("Only admins and organizers can create events.", "error")
        return redirect(url_for("index"))

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    capacity = request.form.get("capacity", "").strip()

    if not title or not capacity:
        flash("Event title and capacity are required.", "error")
        return redirect(url_for("dashboard"))

    try:
        capacity = int(capacity)

        if capacity <= 0:
            raise ValueError

    except ValueError:
        flash("Enter a valid event capacity.", "error")
        return redirect(url_for("dashboard"))

    created_by = session["user_id"] if session.get("role") == "organizer" else None

    with get_db() as db:
        db.execute("""
            INSERT INTO workshops (title, description, capacity, created_at, created_by)
            VALUES (?, ?, ?, ?, ?)
        """, (title, description, capacity, current_time(), created_by))

    flash("Event created successfully!", "success")

    if session.get("role") == "organizer":
        return redirect(url_for("organizer_dashboard"))

    return redirect(url_for("admin_dashboard"))


@app.route("/register", methods=["GET", "POST"])
def register():
    with get_db() as db:
        workshops = db.execute(
            "SELECT * FROM workshops ORDER BY id DESC"
        ).fetchall()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        workshop_id = request.form.get("workshop_id", "").strip()

        if not all([name, email, password, confirm_password, workshop_id]):
            flash("Please fill in all required fields.", "error")
            return render_template("register.html", workshops=workshops)

        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Enter a valid email address.", "error")
            return render_template("register.html", workshops=workshops)

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")
            return render_template("register.html", workshops=workshops)

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("register.html", workshops=workshops)

        try:
            workshop_id = int(workshop_id)
        except ValueError:
            flash("Invalid event selected.", "error")
            return render_template("register.html", workshops=workshops)

        with get_db() as db:
            db.execute("BEGIN IMMEDIATE")

            event = db.execute(
                "SELECT * FROM workshops WHERE id = ?", (workshop_id,)
            ).fetchone()

            if not event:
                flash("Event not found.", "error")
                return render_template("register.html", workshops=workshops)

            user = db.execute(
                "SELECT * FROM users WHERE email = ?", (email,)
            ).fetchone()

            if user:
                if user["role"] != "participant":
                    flash("This email belongs to another account type.", "error")
                    return render_template("register.html", workshops=workshops)

                if not check_password_hash(user["password_hash"], password):
                    flash("Incorrect password for this participant account.", "error")
                    return render_template("register.html", workshops=workshops)

            participant = db.execute(
                "SELECT * FROM participants WHERE email = ?", (email,)
            ).fetchone()

            registered_count = db.execute("""
                SELECT COUNT(*) FROM registrations WHERE workshop_id = ?
            """, (workshop_id,)).fetchone()[0]

            existing_registration = None

            if participant:
                existing_registration = db.execute("""
                    SELECT id FROM registrations
                    WHERE participant_id = ? AND workshop_id = ?
                """, (participant["id"], workshop_id)).fetchone()

            if existing_registration:
                flash("You are already registered for this event. Please log in.", "info")
                return redirect(url_for("login"))

            if registered_count >= event["capacity"]:
                flash("This event has reached its capacity.", "error")
                return render_template("register.html", workshops=workshops)

            if not participant:
                code = secrets.token_hex(5).upper()

                cursor = db.execute("""
                    INSERT INTO participants (name, email, code, created_at)
                    VALUES (?, ?, ?, ?)
                """, (name, email, code, current_time()))

                participant_id = cursor.lastrowid

            else:
                participant_id = participant["id"]
                code = participant["code"]

            if not user:
                db.execute("""
                    INSERT INTO users
                    (name, email, password_hash, role, created_at)
                    VALUES (?, ?, ?, 'participant', ?)
                """, (
                    name,
                    email,
                    generate_password_hash(password),
                    current_time()
                ))

            db.execute("""
                INSERT INTO registrations (participant_id, workshop_id, registered_at)
                VALUES (?, ?, ?)
            """, (participant_id, workshop_id, current_time()))

            db.execute("""
                INSERT INTO audit_log
                (participant_id, workshop_id, action, details, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                participant_id,
                workshop_id,
                "Registration",
                "Event registration successful.",
                current_time()
            ))

        return render_template(
            "registration_success.html",
            name=name,
            code=code,
            workshop=event
        )

    return render_template("register.html", workshops=workshops)


@app.route("/checkin", methods=["GET", "POST"])
def checkin():
    with get_db() as db:
        workshops = db.execute(
            "SELECT * FROM workshops ORDER BY id DESC"
        ).fetchall()

    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        workshop_id = request.form.get("workshop_id", "").strip()

        if not code or not workshop_id:
            flash("Enter your check-in code and select an event.", "error")
            return render_template("checkin.html", workshops=workshops)

        try:
            workshop_id = int(workshop_id)
        except ValueError:
            flash("Invalid event selected.", "error")
            return render_template("checkin.html", workshops=workshops)

        with get_db() as db:
            db.execute("BEGIN IMMEDIATE")

            participant = db.execute(
                "SELECT * FROM participants WHERE code = ?", (code,)
            ).fetchone()

            event = db.execute(
                "SELECT * FROM workshops WHERE id = ?", (workshop_id,)
            ).fetchone()

            if not participant or not event:
                flash("Invalid check-in code or event.", "error")
                return render_template("checkin.html", workshops=workshops)

            registration = db.execute("""
                SELECT id FROM registrations
                WHERE participant_id = ? AND workshop_id = ?
            """, (participant["id"], workshop_id)).fetchone()

            if not registration:
                flash("You are not registered for this event.", "error")
                return render_template("checkin.html", workshops=workshops)

            already_checked = db.execute("""
                SELECT id FROM attendance
                WHERE participant_id = ? AND workshop_id = ?
            """, (participant["id"], workshop_id)).fetchone()

            if already_checked:
                flash("You have already checked in.", "error")
                return render_template("checkin.html", workshops=workshops)

            attended = db.execute("""
                SELECT COUNT(*) FROM attendance WHERE workshop_id = ?
            """, (workshop_id,)).fetchone()[0]

            if attended >= event["capacity"]:
                flash("Event attendance capacity has been reached.", "error")
                return render_template("checkin.html", workshops=workshops)

            db.execute("""
                INSERT INTO attendance (participant_id, workshop_id, checked_in_at)
                VALUES (?, ?, ?)
            """, (participant["id"], workshop_id, current_time()))

            db.execute("""
                INSERT INTO audit_log
                (participant_id, workshop_id, action, details, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                participant["id"],
                workshop_id,
                "Check-in",
                "Participant checked in successfully.",
                current_time()
            ))

        flash("Check-in successful! Welcome to the event.", "success")
        return redirect(url_for("checkin"))

    return render_template("checkin.html", workshops=workshops)


@app.route("/api/dashboard")
def api_dashboard():
    return jsonify(dashboard_data())


@app.route("/history")
@login_required
def history():
    if session.get("role") not in ("admin", "organizer"):
        flash("You do not have permission to view activity history.", "error")
        return redirect(url_for("index"))

    with get_db() as db:
        query = """
            SELECT a.*, p.name AS participant_name, w.title AS workshop_title
            FROM audit_log a
            LEFT JOIN participants p ON p.id = a.participant_id
            LEFT JOIN workshops w ON w.id = a.workshop_id
        """

        params = []

        if session.get("role") == "organizer":
            query += " WHERE w.created_by = ?"
            params.append(session["user_id"])

        query += " ORDER BY a.id DESC LIMIT 100"
        logs = db.execute(query, params).fetchall()

    return render_template("history.html", logs=logs)


init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, threaded=True)
