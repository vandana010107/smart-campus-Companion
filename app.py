from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
from datetime import date
from functools import wraps
import os
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
from openai import OpenAI
client = OpenAI()


app = Flask(__name__)
app.secret_key = "smartcampussecret"


UPLOAD_FOLDER = "static/uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
# -----------------------------
# Database Connection
# -----------------------------
def get_db_connection():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn


# -----------------------------
# Login Required Decorator
# -----------------------------
def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if "username" not in session:
                return redirect(url_for("login"))

            if role and session.get("role") != role:
                return redirect(url_for("login"))

            return f(*args, **kwargs)
        return wrapped
    return decorator


# -----------------------------
# Create Tables
# -----------------------------
def create_tables():
    conn = get_db_connection()

    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            full_name TEXT,
            email TEXT,
            phone TEXT,
            roll_number TEXT,
            department TEXT,
            year TEXT
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            venue TEXT NOT NULL
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department TEXT NOT NULL,
            subject TEXT NOT NULL,
            title TEXT NOT NULL,
            file_link TEXT NOT NULL
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    priority TEXT NOT NULL,
    date TEXT NOT NULL
)
    ''')

    conn.execute('''
    CREATE TABLE IF NOT EXISTS sos_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    full_name TEXT,
    roll_number TEXT,
    department TEXT,
    phone TEXT,
    latitude TEXT,
    longitude TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
)
''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            type TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()


# -----------------------------
# Insert Default Users
# -----------------------------
def insert_default_users():
    conn = get_db_connection()

    users = conn.execute("SELECT * FROM users").fetchall()

    if not users:
        conn.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ("student", "1234", "student")
        )
        conn.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ("admin", "admin123", "admin")
        )

    conn.commit()
    conn.close()


create_tables()
insert_default_users()


# -----------------------------
# Routes
# -----------------------------
@app.route("/")
def home():
    return redirect(url_for("login"))


# -----------------------------
# Login
# -----------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (username, password)
        ).fetchone()
        conn.close()

        if user:
            session["username"] = user["username"]
            session["role"] = user["role"]

            if user["role"] == "student":
                return redirect(url_for("student_dashboard"))
            else:
                return redirect(url_for("admin_dashboard"))

        return "Invalid Credentials"

    return render_template("login.html")


# -----------------------------
# Student Dashboard
# -----------------------------
@app.route("/student")
@login_required(role="student")
def student_dashboard():
    conn = get_db_connection()

    events = conn.execute("SELECT * FROM events").fetchall()
    notes = conn.execute("SELECT * FROM notes").fetchall()
    announcements = conn.execute(
        "SELECT * FROM announcements ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "student_dashboard.html",
        events=events,
        notes=notes,
        announcements=announcements
    )


# -----------------------------
# Admin Dashboard
# -----------------------------
@app.route("/admin")
@login_required(role="admin")
def admin_dashboard():
    conn = get_db_connection()

    today = str(date.today())

    events = conn.execute("SELECT * FROM events").fetchall()
    notes = conn.execute("SELECT * FROM notes").fetchall()
    announcements = conn.execute(
        "SELECT * FROM announcements ORDER BY id DESC"
    ).fetchall()
    students = conn.execute(
        "SELECT * FROM users WHERE role='student'"
    ).fetchall()

    recent_events = conn.execute(
        "SELECT * FROM events WHERE date = ?",
        (today,)
    ).fetchall()

    upcoming_events = conn.execute(
        "SELECT * FROM events WHERE date > ?",
        (today,)
    ).fetchall()

    conn.close()

    return render_template(
        "admin_dashboard.html",
        event_count=len(events),
        notes_count=len(notes),
        announcement_count=len(announcements),
        student_count=len(students),
        recent_events=recent_events,
        upcoming_events=upcoming_events
    )


# -----------------------------
# Events Management
# -----------------------------
@app.route("/manage_events")
@login_required(role="admin")
def manage_events():
    search = request.args.get("search")

    conn = get_db_connection()

    if search:
        events = conn.execute(
            "SELECT * FROM events WHERE title LIKE ?",
            ('%' + search + '%',)
        ).fetchall()
    else:
        events = conn.execute(
            "SELECT * FROM events ORDER BY id DESC"
        ).fetchall()

    conn.close()

    return render_template("manage_events.html", events=events)


@app.route("/add_event", methods=["GET", "POST"])
@login_required(role="admin")
def add_event():

    if request.method == "POST":

        title = request.form.get("title")
        category = request.form.get("category")
        description = request.form.get("description")
        date = request.form.get("date")
        time = request.form.get("time")
        venue = request.form.get("venue")

        conn = get_db_connection()

        conn.execute(
            "INSERT INTO events (title, category, description, date, time, venue) VALUES (?, ?, ?, ?, ?, ?)",
            (title, category, description, date, time, venue)
        )

        conn.execute(
            "INSERT INTO notifications (title, message, type) VALUES (?, ?, ?)",
            (
                "Upcoming Event",
                f"{title} on {date} at {time}",
                "event"
            )
        )

        conn.commit()
        conn.close()

        return redirect(url_for("manage_events"))

    return render_template("add_event.html")


@app.route("/delete_event/<int:event_id>")
@login_required(role="admin")
def delete_event(event_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM events WHERE id=?", (event_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("manage_events"))


@app.route("/edit_event/<int:event_id>", methods=["GET", "POST"])
@login_required(role="admin")
def edit_event(event_id):
    conn = get_db_connection()

    if request.method == "POST":
        conn.execute("""
            UPDATE events
            SET title=?, category=?, description=?, date=?, time=?, venue=?
            WHERE id=?
        """, (
            request.form["title"],
            request.form["category"],
            request.form["description"],
            request.form["date"],
            request.form["time"],
            request.form["venue"],
            event_id
        ))
        conn.commit()
        conn.close()
        return redirect(url_for("manage_events"))

    event = conn.execute(
        "SELECT * FROM events WHERE id=?",
        (event_id,)
    ).fetchone()

    conn.close()

    return render_template("edit_event.html", event=event)


# -----------------------------
# Notes
# -----------------------------
@app.route("/add_note", methods=["GET", "POST"])
@login_required(role="admin")
def add_note():

    conn = get_db_connection()

    if request.method == "POST":

        department = request.form["department"]
        subject = request.form["subject"]
        file = request.files["file"]

        if file:

            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            file.save(filepath)

            file_size = round(os.path.getsize(filepath) / (1024 * 1024), 2)

            conn.execute(
                "INSERT INTO notes (department, subject, title, file_link) VALUES (?, ?, ?, ?)",
                (
                    department,
                    subject,
                    filename,
                    filepath
                )
            )

            conn.commit()

    notes = conn.execute(
        "SELECT * FROM notes ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template("upload_notes.html", notes=notes)


@app.route("/delete_note/<int:note_id>")
@login_required(role="admin")
def delete_note(note_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM notes WHERE id=?", (note_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_dashboard"))


# -----------------------------
# Manage Announcements
# -----------------------------
@app.route("/manage_announcements")
@login_required(role="admin")
def manage_announcements():

    conn = get_db_connection()

    announcements = conn.execute(
        "SELECT * FROM announcements ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "admin_announcements.html",
        announcements=announcements,
        show_form=False
    )


@app.route("/add_announcement", methods=["GET", "POST"])
@login_required(role="admin")
def add_announcement():

    if request.method == "POST":

        today = date.today()

        conn = get_db_connection()

        conn.execute(
            "INSERT INTO announcements (title, message, priority, date) VALUES (?, ?, ?, ?)",
            (
                request.form["title"],
                request.form["message"],
                request.form["priority"],
                today
            )
        )
        conn.execute(
            "INSERT INTO notifications (title, message, type) VALUES (?, ?, ?)",
            (
                "Important Announcement",
                request.form["message"],
                "announcement"
            )
        )
        conn.commit()
        conn.close()

        return redirect(url_for("manage_announcements"))

    return render_template("admin_announcements.html", show_form=True)


@app.route("/edit_announcement/<int:announcement_id>", methods=["GET", "POST"])
@login_required(role="admin")
def edit_announcement(announcement_id):
    conn = get_db_connection()

    if request.method == "POST":
        conn.execute("""
            UPDATE announcements
            SET title=?, message=?, date=?
            WHERE id=?
        """, (
            request.form["title"],
            request.form["message"],
            request.form["date"],
            announcement_id
        ))
        conn.commit()
        conn.close()
        return redirect(url_for("manage_announcements"))

    announcement = conn.execute(
        "SELECT * FROM announcements WHERE id=?",
        (announcement_id,)
    ).fetchone()

    conn.close()

    return render_template(
        "edit_announcement.html",
        announcement=announcement
    )


@app.route("/delete_announcement/<int:announcement_id>")
@login_required(role="admin")
def delete_announcement(announcement_id):
    conn = get_db_connection()
    conn.execute(
        "DELETE FROM announcements WHERE id=?",
        (announcement_id,)
    )
    conn.commit()
    conn.close()

    return redirect(url_for("manage_announcements"))

# -----------------------------
# SOS
# -----------------------------
@app.route("/send_sos", methods=["POST"])
@login_required(role="student")
def send_sos():
    latitude = request.form["latitude"]
    longitude = request.form["longitude"]

    conn = get_db_connection()

    # Remove old alerts
    conn.execute("DELETE FROM sos_alerts")

    user = conn.execute(
        "SELECT * FROM users WHERE username=?",
        (session["username"],)
    ).fetchone()

    # Get local IST time
    ist_time = datetime.utcnow() + timedelta(hours=5, minutes=30)
    ist_time_str = ist_time.strftime("%Y-%m-%d %H:%M:%S")

    conn.execute("""
        INSERT INTO sos_alerts
        (username, full_name, roll_number, department, phone, latitude, longitude, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        user["username"],
        user["full_name"],
        user["roll_number"],
        user["department"],
        user["phone"],
        latitude,
        longitude,
        ist_time_str
    ))

    conn.commit()
    conn.close()

    return "SOS Sent"


@app.route("/view_sos")
@login_required(role="admin")
def view_sos():
    conn = get_db_connection()
    alerts = conn.execute(
        "SELECT * FROM sos_alerts ORDER BY timestamp DESC"
    ).fetchall()
    conn.close()
    return render_template("view_sos.html", alerts=alerts)


# -----------------------------
# Campus Map
# -----------------------------
@app.route("/campus_map")
@login_required()
def campus_map():
    return render_template("campus_map.html")


# -----------------------------
# Logout
# -----------------------------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/notes")
@login_required(role="student")
def student_notes():

    conn = get_db_connection()
    notes = conn.execute("SELECT * FROM notes").fetchall()
    conn.close()

    return render_template("notes_hub.html", notes=notes)


@app.route("/events")
@login_required(role="student")
def student_events():

    conn = get_db_connection()

    events = conn.execute(
        "SELECT * FROM events ORDER BY date ASC"
    ).fetchall()

    announcements = conn.execute(
        "SELECT * FROM announcements ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "student_events.html",
        events=events,
        announcements=announcements
    )


@app.route("/sos")
@login_required(role="student")
def sos_page():
    return render_template("sos.html")





@app.route("/notifications")
@login_required(role="student")
def notifications():

    conn = get_db_connection()

    notifications = conn.execute(
        "SELECT * FROM notifications ORDER BY created_at DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "notifications.html",
        notifications=notifications
    )

@app.route("/mark_read/<int:notification_id>")
@login_required(role="student")
def mark_read(notification_id):

    conn = get_db_connection()

    conn.execute(
        "UPDATE notifications SET is_read=1 WHERE id=?",
        (notification_id,)
    )

    conn.commit()
    conn.close()

    return redirect(url_for("notifications"))

@app.route("/delete_notification/<int:notification_id>")
@login_required(role="student")
def delete_notification(notification_id):

    conn = get_db_connection()

    conn.execute(
        "DELETE FROM notifications WHERE id=?",
        (notification_id,)
    )

    conn.commit()
    conn.close()

    return redirect(url_for("notifications"))

@app.route("/mark_all_read")
@login_required(role="student")
def mark_all_read():

    conn = get_db_connection()

    conn.execute(
        "UPDATE notifications SET is_read=1"
    )

    conn.commit()
    conn.close()

    return redirect(url_for("notifications"))

@app.route("/notes_hub")
@login_required(role="student")
def notes_hub():

    department = request.args.get("department")

    conn = get_db_connection()

    if department:
        notes = conn.execute(
            "SELECT * FROM notes WHERE department=?",
            (department,)
        ).fetchall()
    else:
        notes = conn.execute(
            "SELECT * FROM notes ORDER BY id DESC"
        ).fetchall()

    conn.close()

    return render_template("notes_hub.html", notes=notes)

@app.route("/profile", methods=["GET","POST"])
@login_required(role="student")
def profile():

    conn = get_db_connection()

    if request.method == "POST":

        conn.execute("""
        UPDATE users
        SET full_name=?,
            email=?,
            phone=?,
            roll_number=?,
            department=?,
            year=?
        WHERE username=?
        """,(
            request.form["full_name"],
            request.form["email"],
            request.form["phone"],
            request.form["roll_number"],
            request.form["department"],
            request.form["year"],
            session["username"]
        ))

        conn.commit()

    user = conn.execute(
        "SELECT * FROM users WHERE username=?",
        (session["username"],)
    ).fetchone()

    conn.close()

    return render_template("profile.html", user=user)

@app.route("/ai_chatbot")
@login_required(role="student")
def ai_chatbot():
    return render_template("chatbot.html")

@app.route("/ask_ai", methods=["POST"])
@login_required(role="student")
def ask_ai():
    user_msg = request.json.get("message").lower()

    conn = get_db_connection()

    events = conn.execute("SELECT * FROM events ORDER BY date ASC").fetchall()
    notes = conn.execute("SELECT * FROM notes").fetchall()
    announcements = conn.execute("SELECT * FROM announcements ORDER BY id DESC").fetchall()

    conn.close()

    reply = ""

    # 🔹 GREETING
    if any(word in user_msg for word in ["hi", "hello", "hey"]):
        reply = "Hello 👋 I'm your Smart Campus Assistant! How can I help you today?"

    # 🔹 EVENTS
    elif "event" in user_msg or "program" in user_msg:
        if events:
            reply = "📅 Here are the upcoming events:\n"
            for e in events[:5]:
                reply += f"• {e['title']} on {e['date']} at {e['venue']}\n"
        else:
            reply = "No events available right now."

    # 🔹 TODAY EVENTS
    elif "today" in user_msg and "event" in user_msg:
        today = str(date.today())
        today_events = [e for e in events if e["date"] == today]

        if today_events:
            reply = "📍 Events happening today:\n"
            for e in today_events:
                reply += f"• {e['title']} at {e['time']} in {e['venue']}\n"
        else:
            reply = "No events scheduled for today."

    # 🔹 NOTES
    elif "note" in user_msg or "study" in user_msg:
        if notes:
            reply = "📚 Available study notes:\n"
            for n in notes[:5]:
                reply += f"• {n['title']} ({n['department']})\n"
        else:
            reply = "No notes uploaded yet."

    # 🔹 DEPARTMENT FILTER
    elif "cse" in user_msg:
        cse_notes = [n for n in notes if "cse" in n["department"].lower()]
        if cse_notes:
            reply = "💻 CSE Notes:\n"
            for n in cse_notes:
                reply += f"• {n['title']}\n"
        else:
            reply = "No CSE notes available."

    # 🔹 ANNOUNCEMENTS
    elif "announcement" in user_msg or "notice" in user_msg:
        if announcements:
            reply = "📢 Latest announcements:\n"
            for a in announcements[:3]:
                reply += f"• {a['title']} - {a['date']}\n"
        else:
            reply = "No announcements right now."

    # 🔹 CAMPUS NAVIGATION
    elif "library" in user_msg:
        reply = "📍 The library is located near the academic block."

    elif "canteen" in user_msg or "food" in user_msg:
        reply = "🍽️ The canteen is near the main gate."

    elif "parking" in user_msg:
        reply = "🚗 Parking area is available near the entrance."

    elif "auditorium" in user_msg:
        reply = "🎤 Auditorium is located in the central campus area."

    # 🔹 EMERGENCY
    elif "emergency" in user_msg or "sos" in user_msg:
        reply = "🚨 In case of emergency, use the SOS button on your dashboard."

    # 🔹 INTELLIGENT FALLBACK
    else:
        reply = (
            "🤖 I can help you with:\n"
            "• Events 📅\n"
            "• Notes 📚\n"
            "• Announcements 📢\n"
            "• Campus locations 📍\n"
            "• Emergency help 🚨\n\n"
            "Try asking something like:\n"
            "👉 'Show events'\n"
            "👉 'CSE notes'\n"
            "👉 'Where is library?'"
        )
    reply = "🤖 " + reply
    return {"reply": reply}
# -----------------------------
if __name__ == "__main__":
    app.run(debug=True)