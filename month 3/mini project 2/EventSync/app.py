
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
import sqlite3
import secrets
import re
from pathlib import Path
from datetime import datetime
from contextlib import contextmanager

app = Flask(__name__)
app.secret_key = "eventsync-local-secret-key"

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

        count = db.execute(
            "SELECT COUNT(*) FROM workshops"
        ).fetchone()[0]

        if count == 0:
            events = [
                ("College Symposium", "A platform for technical presentations and knowledge sharing.", 100),
                ("Inter College Hackathon", "Build innovative solutions with your team.", 50),
                ("College Tech Fest", "Explore technology, creativity and innovation.", 150),
                ("Guest Lecture", "Learn from industry experts and professionals.", 80)
            ]

            for title, description, capacity in events:
                db.execute("""
                    INSERT INTO workshops
                    (title, description, capacity, created_at)
                    VALUES (?, ?, ?, ?)
                """, (title, description, capacity, current_time()))

        # Safely rename the original demo event only if it has no registrations.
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


def dashboard_data():
    with get_db() as db:
        rows = db.execute("""
            SELECT
                w.*,
                COUNT(DISTINCT r.id) AS registered_count,
                COUNT(DISTINCT a.id) AS checked_in_count
            FROM workshops w
            LEFT JOIN registrations r ON r.workshop_id = w.id
            LEFT JOIN attendance a ON a.workshop_id = w.id
            GROUP BY w.id
            ORDER BY w.id DESC
        """).fetchall()

        return [dict(row) for row in rows]


@app.route("/")
def index():
    return render_template("index.html", workshops=dashboard_data())


@app.route("/workshops", methods=["POST"])
def create_workshop():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    capacity = request.form.get("capacity", "").strip()

    if not title or not capacity:
        flash("Event title and capacity are required.", "error")
        return redirect(url_for("index"))

    try:
        capacity = int(capacity)
        if capacity <= 0:
            raise ValueError
    except ValueError:
        flash("Enter a valid event capacity.", "error")
        return redirect(url_for("index"))

    with get_db() as db:
        db.execute("""
            INSERT INTO workshops
            (title, description, capacity, created_at)
            VALUES (?, ?, ?, ?)
        """, (title, description, capacity, current_time()))

    flash("Event created successfully!", "success")
    return redirect(url_for("index"))


@app.route("/register", methods=["GET", "POST"])
def register():
    with get_db() as db:
        workshops = db.execute(
            "SELECT * FROM workshops ORDER BY id DESC"
        ).fetchall()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        workshop_id = request.form.get("workshop_id", "").strip()

        if not name or not email or not workshop_id:
            flash("Please fill in all required fields.", "error")
            return render_template("register.html", workshops=workshops)

        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Enter a valid email address.", "error")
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

            existing = db.execute("""
                SELECT p.id
                FROM participants p
                JOIN registrations r ON r.participant_id = p.id
                WHERE p.email = ? AND r.workshop_id = ?
            """, (email, workshop_id)).fetchone()

            if existing:
                flash("You are already registered for this event.", "error")
                return render_template("register.html", workshops=workshops)

            registered = db.execute("""
                SELECT COUNT(*) FROM registrations
                WHERE workshop_id = ?
            """, (workshop_id,)).fetchone()[0]

            if registered >= event["capacity"]:
                flash("This event has reached its capacity.", "error")
                return render_template("register.html", workshops=workshops)

            participant = db.execute(
                "SELECT * FROM participants WHERE email = ?", (email,)
            ).fetchone()

            if participant:
                participant_id = participant["id"]
                code = participant["code"]
            else:
                code = secrets.token_hex(5).upper()

                cursor = db.execute("""
                    INSERT INTO participants
                    (name, email, code, created_at)
                    VALUES (?, ?, ?, ?)
                """, (name, email, code, current_time()))

                participant_id = cursor.lastrowid

            db.execute("""
                INSERT INTO registrations
                (participant_id, workshop_id, registered_at)
                VALUES (?, ?, ?)
            """, (participant_id, workshop_id, current_time()))

            db.execute("""
                INSERT INTO audit_log
                (participant_id, workshop_id, action, details, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                participant_id, workshop_id,
                "Registration", "Event registration successful.",
                current_time()
            ))

            participant_name = name

        return render_template(
            "registration_success.html",
            name=participant_name,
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
                SELECT COUNT(*) FROM attendance
                WHERE workshop_id = ?
            """, (workshop_id,)).fetchone()[0]

            if attended >= event["capacity"]:
                flash("Event attendance capacity has been reached.", "error")
                return render_template("checkin.html", workshops=workshops)

            db.execute("""
                INSERT INTO attendance
                (participant_id, workshop_id, checked_in_at)
                VALUES (?, ?, ?)
            """, (participant["id"], workshop_id, current_time()))

            db.execute("""
                INSERT INTO audit_log
                (participant_id, workshop_id, action, details, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                participant["id"], workshop_id,
                "Check-in", "Participant checked in successfully.",
                current_time()
            ))

        flash("Check-in successful! Welcome to the event.", "success")
        return redirect(url_for("checkin"))

    return render_template("checkin.html", workshops=workshops)


@app.route("/api/dashboard")
def api_dashboard():
    return jsonify(dashboard_data())


@app.route("/history")
def history():
    with get_db() as db:
        logs = db.execute("""
            SELECT
                a.*,
                p.name AS participant_name,
                w.title AS workshop_title
            FROM audit_log a
            LEFT JOIN participants p ON p.id = a.participant_id
            LEFT JOIN workshops w ON w.id = a.workshop_id
            ORDER BY a.id DESC
            LIMIT 100
        """).fetchall()

    return render_template("history.html", logs=logs)


init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, threaded=True)
