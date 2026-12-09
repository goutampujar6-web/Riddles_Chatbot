import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from backend.ollama_client import generate_riddle


PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
DATABASE_PATH = PROJECT_ROOT / "database" / "chat_history.db"

app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
app.config["DATABASE_PATH"] = DATABASE_PATH


def get_db_connection():
    connection = sqlite3.connect(app.config["DATABASE_PATH"])
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def db_connection():
    connection = get_db_connection()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database():
    database_path = Path(app.config["DATABASE_PATH"])
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with db_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_conversation
                ON messages (conversation_id, id);
            """
        )


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_conversation(connection, title):
    timestamp = utc_now()
    cursor = connection.execute(
        "INSERT INTO conversations (title, created_at, updated_at) VALUES (?, ?, ?)",
        (title[:60], timestamp, timestamp),
    )
    return cursor.lastrowid


initialize_database()


@app.route("/")
def home():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/conversations", methods=["GET"])
def list_conversations():
    with db_connection() as connection:
        rows = connection.execute(
            """
            SELECT c.id, c.title, c.updated_at,
                   (SELECT message FROM messages
                    WHERE conversation_id = c.id ORDER BY id DESC LIMIT 1) AS preview
            FROM conversations AS c
            ORDER BY c.updated_at DESC, c.id DESC
            """
        ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/conversations/<int:conversation_id>", methods=["GET"])
def get_conversation(conversation_id):
    with db_connection() as connection:
        conversation = connection.execute(
            "SELECT id, title FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        if conversation is None:
            return jsonify({"error": "Conversation not found."}), 404
        messages = connection.execute(
            """
            SELECT role, message, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id
            """,
            (conversation_id,),
        ).fetchall()

    return jsonify({
        "id": conversation["id"],
        "title": conversation["title"],
        "messages": [dict(message) for message in messages],
    })


@app.route("/conversations/<int:conversation_id>", methods=["DELETE"])
def delete_conversation(conversation_id):
    with db_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conversation_id,),
        )
    if cursor.rowcount == 0:
        return jsonify({"error": "Conversation not found."}), 404
    return jsonify({"success": True})


@app.route("/conversations", methods=["DELETE"])
def delete_all_conversations():
    with db_connection() as connection:
        connection.execute("DELETE FROM conversations")
    return jsonify({"success": True})


@app.route("/generate-riddle", methods=["POST"])
def create_riddle():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "Request body must be valid JSON."}), 400

    query = data.get("query", "")
    conversation_id = data.get("conversation_id")
    if not isinstance(query, str) or not query.strip():
        return jsonify({"success": False, "error": "Please enter a message."}), 400

    try:
        with db_connection() as connection:
            if conversation_id is None:
                conversation_id = create_conversation(connection, query.strip())
            elif not isinstance(conversation_id, int) or isinstance(conversation_id, bool):
                return jsonify({"success": False, "error": "Invalid conversation ID."}), 400
            elif connection.execute(
                "SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)
            ).fetchone() is None:
                return jsonify({"success": False, "error": "Conversation not found."}), 404

            user_time = utc_now()
            connection.execute(
                """
                INSERT INTO messages (conversation_id, role, message, created_at)
                VALUES (?, 'user', ?, ?)
                """,
                (conversation_id, query.strip(), user_time),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (user_time, conversation_id),
            )

        with db_connection() as connection:
            history_rows = connection.execute(
                """
                SELECT role, message
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id
                """,
                (conversation_id,),
            ).fetchall()
        conversation_history = [
            {"role": row["role"], "content": row["message"]}
            for row in history_rows
        ]
        riddle = generate_riddle(
            query=query.strip(),
            conversation_history=conversation_history,
        )
        assistant_time = utc_now()
        with db_connection() as connection:
            connection.execute(
                """
                INSERT INTO messages (conversation_id, role, message, created_at)
                VALUES (?, 'assistant', ?, ?)
                """,
                (conversation_id, riddle, assistant_time),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (assistant_time, conversation_id),
            )

        return jsonify({
            "success": True,
            "riddle": riddle,
            "conversation_id": conversation_id,
            "created_at": assistant_time,
        })
    except Exception as error:
        app.logger.exception("Failed to generate or save riddle")
        return jsonify({
            "success": False,
            "error": f"Could not generate a riddle: {error}",
            "conversation_id": conversation_id,
        }), 502


if __name__ == "__main__":
    app.run(debug=True, port=5000)
