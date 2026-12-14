#--- backend for Game Progress Tracker ---
import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///entries.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")

db = SQLAlchemy(app)


class Entry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_name = db.Column(db.String(120), nullable=False)
    progress_text = db.Column(db.Text, nullable=False)
    priority = db.Column(db.Integer, nullable=False, default=3)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "game_name": self.game_name,
            "progress_text": self.progress_text,
            "priority": self.priority,
            "created_at": self.created_at.isoformat(),
        }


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
        errors.append("progress_text is required")
    if priority is not None and not (1 <= priority <= 5):
        errors.append("priority must be between 1 and 5")
    return errors


# --- Pages ---

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/entries")
def entries():
    all_entries = Entry.query.order_by(Entry.priority.asc(), Entry.created_at.desc()).all()
    return render_template("gameprogress.html", entries=all_entries)


@app.route("/entries/new", methods=["POST"])
def create_entry_form():
    errors = validate_entry(request.form)
    if errors:
        all_entries = Entry.query.order_by(Entry.priority.asc()).all()
        return render_template("gameprogress.html", entries=all_entries, errors=errors), 400
    entry = Entry(
        game_name=request.form["game_name"].strip(),
        progress_text=request.form["progress_text"].strip(),
        priority=int(request.form["priority"]),
    )
    db.session.add(entry)
    db.session.commit()
    return redirect(url_for("entries"))


# --- JSON API (for curl testing + future JS) ---

@app.route("/api/entries", methods=["GET"])
def list_entries():
    return jsonify([e.to_dict() for e in Entry.query.order_by(Entry.priority.asc()).all()])


@app.route("/api/entries", methods=["POST"])
def create_entry_api():
    data = request.get_json(silent=True) or {}
    errors = validate_entry(data)
    if errors:
        return jsonify({"errors": errors}), 400
    entry = Entry(
        game_name=data["game_name"].strip(),
        progress_text=data["progress_text"].strip(),
        priority=int(data["priority"]),
    )
    db.session.add(entry)
    db.session.commit()
    return jsonify(entry.to_dict()), 201


@app.route("/api/entries/<int:entry_id>", methods=["PUT"])
def update_entry(entry_id):
    entry = db.session.get(Entry, entry_id)
    if not entry:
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


@app.route("/entries/<int:entry_id>/finish", methods=["POST"])
def finish_entry(entry_id):
    entry = db.session.get(Entry, entry_id)
    if not entry:
        return "Not found", 404
    db.session.delete(entry)
    db.session.commit()
    return redirect(url_for("entries"))

@app.route("/entries/<int:entry_id>", methods=["GET", "POST"])
def get_entry(entry_id):
    entry = db.session.get(Entry, entry_id)
    if not entry:
        return "Not found", 404

    if request.method == "POST":
        errors = validate_entry(request.form)
        if errors:
            all_entries = Entry.query.order_by(Entry.priority.asc()).all()
            return render_template("gameprogress.html", entries=all_entries, editing=entry, errors=errors), 400

        entry.game_name = request.form["game_name"].strip()
        entry.progress_text = request.form["progress_text"].strip()
        entry.priority = int(request.form["priority"])
        db.session.commit()
        return redirect(url_for("entries"))

    all_entries = Entry.query.order_by(Entry.priority.asc()).all()
    return render_template("gameprogress.html", entries=all_entries, editing=entry)
with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)