import os
import math
import sqlite3
import secrets
from pathlib import Path
from functools import wraps
from datetime import datetime

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, jsonify, abort
)
from werkzeug.security import generate_password_hash, check_password_hash


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "ambulance.db"

app = Flask(
    __name__,
    template_folder="template",
    static_folder="static"
)

app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("HTTPS_ENABLED") == "1"
)


# ---------------- DATABASE ----------------

def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    db = get_db()
    cursor = db.cursor()

    cursor.executescript("""
    CREATE TABLE IF NOT EXISTS hospitals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        address TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        is_available INTEGER DEFAULT 1,
        has_emergency INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS ambulances (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        driver_name TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        is_available INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL,
        hospital_id INTEGER
    );

    CREATE TABLE IF NOT EXISTS emergencies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        status TEXT NOT NULL,
        ambulance_id INTEGER,
        hospital_id INTEGER,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS patients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        emergency_id INTEGER NOT NULL,
        patient_name TEXT,
        age INTEGER,
        blood_group TEXT,
        injury_description TEXT,
        allergies TEXT
    );

    CREATE TABLE IF NOT EXISTS admin_audit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        admin_id INTEGER NOT NULL,
        emergency_id INTEGER NOT NULL,
        old_status TEXT NOT NULL,
        new_status TEXT NOT NULL,
        changed_at TEXT NOT NULL
    );
    """)

    # Insert sample data only if the tables are empty.
    if cursor.execute("SELECT COUNT(*) FROM hospitals").fetchone()[0] == 0:
        hospitals = [
            ("City General Demo Hospital", "Demo address, Hyderabad",
             17.3850, 78.4867, 1, 1),
            ("Green Valley Demo Hospital", "Demo address, Hyderabad",
             17.4399, 78.4983, 1, 1),
            ("Care Point Demo Hospital", "Demo address, Hyderabad",
             17.4401, 78.3489, 1, 1)
        ]

        cursor.executemany("""
            INSERT INTO hospitals
            (name, address, latitude, longitude, is_available, has_emergency)
            VALUES (?, ?, ?, ?, ?, ?)
        """, hospitals)

    if cursor.execute("SELECT COUNT(*) FROM ambulances").fetchone()[0] == 0:
        ambulances = [
            ("Demo Ambulance 1", "Demo Driver 1", 17.3900, 78.4800, 1),
            ("Demo Ambulance 2", "Demo Driver 2", 17.4300, 78.4900, 1),
            ("Demo Ambulance 3", "Demo Driver 3", 17.4450, 78.3500, 1)
        ]

        cursor.executemany("""
            INSERT INTO ambulances
            (name, driver_name, latitude, longitude, is_available)
            VALUES (?, ?, ?, ?, ?)
        """, ambulances)

    demo_users = [
        ("admin", "Admin@12345", "admin", None),
        ("hospital1", "Hospital@123", "hospital", 1),
        ("hospital2", "Hospital@123", "hospital", 2),
        ("hospital3", "Hospital@123", "hospital", 3)
    ]

    for username, password, role, hospital_id in demo_users:
        existing = cursor.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()

        if not existing:
            cursor.execute("""
                INSERT INTO users (username, password_hash, role, hospital_id)
                VALUES (?, ?, ?, ?)
            """, (
                username,
                generate_password_hash(password),
                role,
                hospital_id
            ))

    db.commit()
    db.close()


# ---------------- SECURITY HELPERS ----------------

def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token


def verify_csrf():
    submitted = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")

    if not expected or not secrets.compare_digest(submitted, expected):
        abort(400, description="Invalid security token. Please refresh the page.")


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "error")
            return redirect(url_for("login"))
        return function(*args, **kwargs)
    return wrapper


def admin_required(function):
    @wraps(function)
    @login_required
    def wrapper(*args, **kwargs):
        if session.get("role") != "admin":
            abort(403)
        return function(*args, **kwargs)
    return wrapper


def hospital_required(function):
    @wraps(function)
    @login_required
    def wrapper(*args, **kwargs):
        if session.get("role") != "hospital":
            abort(403)
        return function(*args, **kwargs)
    return wrapper


# ---------------- DISTANCE CALCULATION ----------------

def calculate_distance(lat1, lon1, lat2, lon2):
    """Calculate straight-line distance using the Haversine formula."""

    radius = 6371

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)
    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return radius * c


def find_nearest_ambulance(db, latitude, longitude):
    ambulances = db.execute("""
        SELECT * FROM ambulances
        WHERE is_available = 1
    """).fetchall()

    if not ambulances:
        return None

    return min(
        ambulances,
        key=lambda ambulance: calculate_distance(
            latitude, longitude,
            ambulance["latitude"], ambulance["longitude"]
        )
    )


def find_nearest_hospital(db, latitude, longitude):
    hospitals = db.execute("""
        SELECT * FROM hospitals
        WHERE is_available = 1 AND has_emergency = 1
    """).fetchall()

    if not hospitals:
        return None

    return min(
        hospitals,
        key=lambda hospital: calculate_distance(
            latitude, longitude,
            hospital["latitude"], hospital["longitude"]
        )
    )


# ---------------- MAIN PAGE ----------------

@app.route("/")
def index():
    return render_template("index.html")
# ---------------- SOS REQUEST ----------------

@app.route("/sos", methods=["POST"])
def sos():
    verify_csrf()

    try:
        latitude = float(request.form.get("latitude", ""))
        longitude = float(request.form.get("longitude", ""))

        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError()

    except (TypeError, ValueError):
        flash("Please provide a valid GPS location.", "error")
        return redirect(url_for("index"))

    db = get_db()

    ambulance = find_nearest_ambulance(db, latitude, longitude)
    hospital = find_nearest_hospital(db, latitude, longitude)

    if ambulance and hospital:
        status = "Assigned"

        db.execute("""
            UPDATE ambulances
            SET is_available = 0
            WHERE id = ?
        """, (ambulance["id"],))
    else:
        status = "Requested"

    cursor = db.execute("""
        INSERT INTO emergencies
        (latitude, longitude, status, ambulance_id, hospital_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        latitude,
        longitude,
        status,
        ambulance["id"] if ambulance else None,
        hospital["id"] if hospital else None,
        datetime.now().isoformat(timespec="seconds")
    ))

    emergency_id = cursor.lastrowid

    patient_name = request.form.get("patient_name", "").strip()[:100]
    age_text = request.form.get("age", "").strip()
    blood_group = request.form.get("blood_group", "").strip()[:20]
    injury = request.form.get("injury_description", "").strip()[:500]
    allergies = request.form.get("allergies", "").strip()[:300]

    age = None
    if age_text:
        try:
            age = int(age_text)
            if not 0 <= age <= 120:
                age = None
        except ValueError:
            age = None

    db.execute("""
        INSERT INTO patients
        (emergency_id, patient_name, age, blood_group, injury_description, allergies)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        emergency_id, patient_name, age,
        blood_group, injury, allergies
    ))

    db.commit()
    db.close()

    return redirect(url_for("tracking", emergency_id=emergency_id))


# ---------------- TRACKING PAGE ----------------

@app.route("/tracking/<int:emergency_id>")
def tracking(emergency_id):
    db = get_db()

    emergency = db.execute("""
        SELECT e.id, e.latitude, e.longitude, e.status,
               e.created_at, a.name AS ambulance_name,
               a.latitude AS ambulance_latitude,
               a.longitude AS ambulance_longitude,
               h.name AS hospital_name,
               h.latitude AS hospital_latitude,
               h.longitude AS hospital_longitude
        FROM emergencies e
        LEFT JOIN ambulances a ON e.ambulance_id = a.id
        LEFT JOIN hospitals h ON e.hospital_id = h.id
        WHERE e.id = ?
    """, (emergency_id,)).fetchone()

    db.close()

    if not emergency:
        abort(404)

    return render_template("tracking.html", emergency=emergency)


@app.route("/api/tracking/<int:emergency_id>")
def tracking_api(emergency_id):
    db = get_db()

    emergency = db.execute("""
        SELECT e.id, e.latitude, e.longitude, e.status,
               a.name AS ambulance_name,
               a.latitude AS ambulance_latitude,
               a.longitude AS ambulance_longitude,
               h.name AS hospital_name,
               h.latitude AS hospital_latitude,
               h.longitude AS hospital_longitude
        FROM emergencies e
        LEFT JOIN ambulances a ON e.ambulance_id = a.id
        LEFT JOIN hospitals h ON e.hospital_id = h.id
        WHERE e.id = ?
    """, (emergency_id,)).fetchone()

    db.close()

    if not emergency:
        abort(404)

    response = jsonify(dict(emergency))
    response.headers["Cache-Control"] = "no-store"
    return response


# ---------------- LOGIN ----------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        verify_csrf()

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()
        db.close()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["hospital_id"] = user["hospital_id"]
            csrf_token()

            if user["role"] == "admin":
                return redirect(url_for("admin"))

            return redirect(url_for("hospital"))

        flash("Incorrect username or password.", "error")

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    verify_csrf()
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("index"))


# ---------------- ADMIN DASHBOARD ----------------

STATUS_TRANSITIONS = {
    "Requested": {"Assigned", "Cancelled"},
    "Assigned": {"En Route", "Cancelled"},
    "En Route": {"Arrived", "Cancelled"},
    "Arrived": {"Completed"},
    "Completed": set(),
    "Cancelled": set()
}


@app.route("/admin")
@admin_required
def admin():
    db = get_db()

    emergencies = db.execute("""
        SELECT e.*, a.name AS ambulance_name,
               h.name AS hospital_name
        FROM emergencies e
        LEFT JOIN ambulances a ON e.ambulance_id = a.id
        LEFT JOIN hospitals h ON e.hospital_id = h.id
        ORDER BY e.id DESC
    """).fetchall()

    audit_logs = db.execute("""
        SELECT admin_audit.*, users.username
        FROM admin_audit
        JOIN users ON admin_audit.admin_id = users.id
        ORDER BY admin_audit.id DESC
        LIMIT 20
    """).fetchall()

    db.close()

    return render_template(
        "admin.html",
        emergencies=emergencies,
        audit_logs=audit_logs,
        transitions=STATUS_TRANSITIONS
    )


@app.route("/admin/emergency/<int:emergency_id>/status", methods=["POST"])
@admin_required
def update_status(emergency_id):
    verify_csrf()

    new_status = request.form.get("status", "")

    if new_status not in STATUS_TRANSITIONS:
        abort(400)

    db = get_db()

    emergency = db.execute(
        "SELECT * FROM emergencies WHERE id = ?",
        (emergency_id,)
    ).fetchone()

    if not emergency:
        db.close()
        abort(404)

    old_status = emergency["status"]

    if new_status not in STATUS_TRANSITIONS.get(old_status, set()):
        db.close()
        flash("That status change is not allowed.", "error")
        return redirect(url_for("admin"))

    db.execute("""
        UPDATE emergencies
        SET status = ?
        WHERE id = ?
    """, (new_status, emergency_id))

    db.execute("""
        INSERT INTO admin_audit
        (admin_id, emergency_id, old_status, new_status, changed_at)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session["user_id"],
        emergency_id,
        old_status,
        new_status,
        datetime.now().isoformat(timespec="seconds")
    ))

    if new_status in ("Completed", "Cancelled") and emergency["ambulance_id"]:
        db.execute("""
            UPDATE ambulances
            SET is_available = 1
            WHERE id = ?
        """, (emergency["ambulance_id"],))

    db.commit()
    db.close()

    flash("Emergency status updated.", "success")
    return redirect(url_for("admin"))


# ---------------- HOSPITAL DASHBOARD ----------------

@app.route("/hospital")
@hospital_required
def hospital():
    db = get_db()

    cases = db.execute("""
        SELECT e.id, e.latitude, e.longitude, e.status, e.created_at,
               p.patient_name, p.age, p.blood_group,
               p.injury_description, p.allergies,
               a.name AS ambulance_name
        FROM emergencies e
        LEFT JOIN patients p ON e.id = p.emergency_id
        LEFT JOIN ambulances a ON e.ambulance_id = a.id
        WHERE e.hospital_id = ?
        ORDER BY e.id DESC
    """, (session["hospital_id"],)).fetchall()

    db.close()

    return render_template("hospital.html", cases=cases)


@app.route("/api/hospital/cases")
@hospital_required
def hospital_cases_api():
    db = get_db()

    cases = db.execute("""
        SELECT e.id, e.status, e.latitude, e.longitude,
               e.created_at, p.patient_name, p.age,
               p.blood_group, p.injury_description, p.allergies
        FROM emergencies e
        LEFT JOIN patients p ON e.id = p.emergency_id
        WHERE e.hospital_id = ?
        ORDER BY e.id DESC
    """, (session["hospital_id"],)).fetchall()

    db.close()

    response = jsonify([dict(case) for case in cases])
    response.headers["Cache-Control"] = "no-store"
    return response


# ---------------- ERROR PAGES ----------------

@app.errorhandler(403)
def forbidden(error):
    return render_template("error.html", message="Access denied."), 403


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", message="Page or emergency not found."), 404


@app.errorhandler(400)
def bad_request(error):
    return render_template(
        "error.html",
        message=getattr(error, "description", "Invalid request.")
    ), 400


# ---------------- START APPLICATION ----------------

if __name__ == "__main__":
    initialize_database()
    app.run(debug=True)