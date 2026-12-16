#--- backend for Game Progress Tracker ---
#--comment for testing of ci/cd and deployment
import os
import re
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///entries.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)


class Entry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    game_name = db.Column(db.String(120), nullable=False)
    progress_text = db.Column(db.Text, nullable=False)
    priority = db.Column(db.Integer, nullable=False, default=3)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "game_name": self.game_name,
            "progress_text": self.progress_text,
            "priority": self.priority,
            "created_at": self.created_at.isoformat(),
        }


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def validate_entry(data):
    errors = []
    game_name = (data.get("game_name") or "").strip()
    progress_text = (data.get("progress_text") or "").strip()
    try:
        priority = int(data.get("priority", 3))
    except (TypeError, ValueError):
        errors.append("priority must be an integer 1-5")
        priority = None
    if not game_name:
        errors.append("game_name is required")
    if not progress_text:
        errors.append("progress/task text is required")
    if priority is not None and not (1 <= priority <= 5):
        errors.append("priority must be between 1 and 5")
    return errors


def validate_signup(email, password, confirm_password):
    errors = []
    if not email or "@" not in email or "." not in email.split("@")[-1]:
        errors.append("Invalid email format, must have a @ and a domain such as .com.")
    if len(password) < 8:
        errors.append("Invalid password length, must be at least 8 characters.")
    if not re.search(r"\d", password):
        errors.append("password must have at least one number")
    if not re.search(r"[^A-Za-z0-9]", password):
        errors.append("password must have at least one special character.")
    if password != confirm_password:
        errors.append("Passwords do not match.")
    return errors


# --- Pages ---

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/entries")
def entries():
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))
    all_entries = Entry.query.filter_by(user_id=user.id).order_by(
        Entry.priority.asc(), Entry.created_at.desc()
    ).all()
    return render_template("gameprogress.html", entries=all_entries)


@app.route("/entries/new", methods=["POST"])
def create_entry_form():
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))
    errors = validate_entry(request.form)
    if errors:
        all_entries = Entry.query.filter_by(user_id=user.id).order_by(
            Entry.priority.asc()
        ).all()
        return render_template("gameprogress.html", entries=all_entries, errors=errors), 400
    entry = Entry(
        user_id=user.id,
        game_name=request.form["game_name"].strip(),
        progress_text=request.form["progress_text"].strip(),
        priority=int(request.form["priority"]),
    )
    db.session.add(entry)
    db.session.commit()
    return redirect(url_for("entries"))


# --- Authentication routes ---

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        errors = validate_signup(email, password, confirm_password)
        if User.query.filter_by(email=email).first():
            errors.append("Email already registered.")
        if errors:
            return render_template("signup.html", errors=errors, email=email), 400

        user = User(
            email=email,
            password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
        )
        db.session.add(user)
        db.session.commit()
        session["user_id"] = user.id
        return redirect(url_for("entries"))

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        user = User.query.filter_by(email=email).first()
        if not user or not bcrypt.check_password_hash(user.password_hash, password):
            return render_template("login.html", error="Invalid email or password."), 401

        session["user_id"] = user.id
        return redirect(url_for("entries"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.context_processor
def inject_user():
    user = None
    if "user_id" in session:
        user = db.session.get(User, session["user_id"])
    return {"current_user": user}


# --- Entry edit/delete ---

@app.route("/entries/<int:entry_id>/finish", methods=["POST"])
def finish_entry(entry_id):
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))
    entry = db.session.get(Entry, entry_id)
    if not entry or entry.user_id != user.id:
        return "Not found", 404
    db.session.delete(entry)
    db.session.commit()
    return redirect(url_for("entries"))


@app.route("/entries/<int:entry_id>", methods=["GET", "POST"])
def get_entry(entry_id):
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))
    entry = db.session.get(Entry, entry_id)
    if not entry or entry.user_id != user.id:
        return "Not found", 404

    if request.method == "POST":
        errors = validate_entry(request.form)
        if errors:
            all_entries = Entry.query.filter_by(user_id=user.id).order_by(
                Entry.priority.asc()
            ).all()
            return render_template("gameprogress.html", entries=all_entries,
                                   editing=entry, errors=errors), 400

        entry.game_name = request.form["game_name"].strip()
        entry.progress_text = request.form["progress_text"].strip()
        entry.priority = int(request.form["priority"])
        db.session.commit()
        return redirect(url_for("entries"))

    all_entries = Entry.query.filter_by(user_id=user.id).order_by(
        Entry.priority.asc()
    ).all()
    return render_template("gameprogress.html", entries=all_entries, editing=entry)


# --- JSON API ---

@app.route("/api/entries", methods=["GET"])
def list_entries():
    user = get_current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    entries = Entry.query.filter_by(user_id=user.id).order_by(
        Entry.priority.asc()
    ).all()
    return jsonify([e.to_dict() for e in entries])


@app.route("/api/entries", methods=["POST"])
def create_entry_api():
    user = get_current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    data = request.get_json(silent=True) or {}
    errors = validate_entry(data)
    if errors:
        return jsonify({"errors": errors}), 400
    entry = Entry(
        user_id=user.id,
        game_name=data["game_name"].strip(),
        progress_text=data["progress_text"].strip(),
        priority=int(data["priority"]),
    )
    db.session.add(entry)
    db.session.commit()
    return jsonify(entry.to_dict()), 201


@app.route("/api/entries/<int:entry_id>", methods=["PUT"])
def update_entry(entry_id):
    user = get_current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    entry = db.session.get(Entry, entry_id)
    if not entry or entry.user_id != user.id:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(silent=True) or {}
    errors = validate_entry(data)
    if errors:
        return jsonify({"errors": errors}), 400
    entry.game_name = data["game_name"].strip()
    entry.progress_text = data["progress_text"].strip()
    entry.priority = int(data["priority"])
    db.session.commit()
    return jsonify(entry.to_dict())


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)