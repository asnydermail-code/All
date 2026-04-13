import sqlite3
import os
from flask import Flask, render_template, request, jsonify, g

app = Flask(__name__)
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "todos.db")

CATEGORIES = {
    "work": [
        "Leads & Prospecting",
        "Client Follow-ups",
        "Deals & Pipeline",
        "Meetings & Calls",
        "Reports & Admin",
    ],
    "personal": [
        "Health & Fitness",
        "Relationships",
    ],
}


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("""
        CREATE TABLE IF NOT EXISTS todos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'medium',
            completed INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.commit()
    db.close()


@app.route("/")
def index():
    return render_template("index.html", categories=CATEGORIES)


@app.route("/api/todos", methods=["GET"])
def get_todos():
    db = get_db()
    todos = db.execute("SELECT * FROM todos ORDER BY created_at DESC").fetchall()
    return jsonify([dict(row) for row in todos])


@app.route("/api/todos", methods=["POST"])
def create_todo():
    data = request.get_json()
    title = data.get("title", "").strip()
    category = data.get("category", "")
    priority = data.get("priority", "medium")

    if not title or not category:
        return jsonify({"error": "Title and category are required"}), 400

    valid_priorities = ("high", "medium", "low")
    if priority not in valid_priorities:
        return jsonify({"error": "Invalid priority"}), 400

    all_categories = CATEGORIES["work"] + CATEGORIES["personal"]
    if category not in all_categories:
        return jsonify({"error": "Invalid category"}), 400

    db = get_db()
    cursor = db.execute(
        "INSERT INTO todos (title, category, priority) VALUES (?, ?, ?)",
        (title, category, priority),
    )
    db.commit()

    todo = db.execute("SELECT * FROM todos WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify(dict(todo)), 201


@app.route("/api/todos/<int:todo_id>", methods=["PATCH"])
def update_todo(todo_id):
    data = request.get_json()
    db = get_db()

    todo = db.execute("SELECT * FROM todos WHERE id = ?", (todo_id,)).fetchone()
    if not todo:
        return jsonify({"error": "Todo not found"}), 404

    if "completed" in data:
        db.execute(
            "UPDATE todos SET completed = ? WHERE id = ?",
            (1 if data["completed"] else 0, todo_id),
        )

    if "priority" in data:
        valid_priorities = ("high", "medium", "low")
        if data["priority"] in valid_priorities:
            db.execute(
                "UPDATE todos SET priority = ? WHERE id = ?",
                (data["priority"], todo_id),
            )

    db.commit()
    updated = db.execute("SELECT * FROM todos WHERE id = ?", (todo_id,)).fetchone()
    return jsonify(dict(updated))


@app.route("/api/todos/<int:todo_id>", methods=["DELETE"])
def delete_todo(todo_id):
    db = get_db()
    todo = db.execute("SELECT * FROM todos WHERE id = ?", (todo_id,)).fetchone()
    if not todo:
        return jsonify({"error": "Todo not found"}), 404

    db.execute("DELETE FROM todos WHERE id = ?", (todo_id,))
    db.commit()
    return jsonify({"message": "Deleted"}), 200


@app.route("/api/stats", methods=["GET"])
def get_stats():
    db = get_db()
    all_categories = CATEGORIES["work"] + CATEGORIES["personal"]
    stats = {}
    for cat in all_categories:
        total = db.execute(
            "SELECT COUNT(*) as c FROM todos WHERE category = ?", (cat,)
        ).fetchone()["c"]
        done = db.execute(
            "SELECT COUNT(*) as c FROM todos WHERE category = ? AND completed = 1",
            (cat,),
        ).fetchone()["c"]
        stats[cat] = {"total": total, "completed": done}
    return jsonify(stats)


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
