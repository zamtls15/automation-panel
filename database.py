import sqlite3
from datetime import datetime

DB_FILE = "panel.db"

def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prompt TEXT NOT NULL,
            model TEXT NOT NULL,
            status TEXT DEFAULT 'running',
            created_at TEXT DEFAULT (datetime('now')),
            finished_at TEXT
        );

        CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER REFERENCES runs(id),
            data TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER REFERENCES runs(id),
            level TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()
    print("Database ready.")

def save_run(prompt, model):
    conn = get_db()
    cur = conn.execute("INSERT INTO runs (prompt, model) VALUES (?, ?)", (prompt, model))
    conn.commit()
    run_id = cur.lastrowid
    conn.close()
    return run_id

def finish_run(run_id, status="done"):
    conn = get_db()
    conn.execute("UPDATE runs SET status=?, finished_at=datetime('now') WHERE id=?", (status, run_id))
    conn.commit()
    conn.close()

def save_result(run_id, data):
    import json
    conn = get_db()
    conn.execute("INSERT INTO results (run_id, data) VALUES (?, ?)", (run_id, json.dumps(data)))
    conn.commit()
    conn.close()

def save_log(run_id, level, message):
    conn = get_db()
    conn.execute("INSERT INTO logs (run_id, level, message) VALUES (?, ?, ?)", (run_id, level, message))
    conn.commit()
    conn.close()

def get_history(limit=50):
    conn = get_db()
    rows = conn.execute("""
        SELECT r.id, r.prompt, r.model, r.status, r.created_at, r.finished_at,
               COUNT(res.id) as result_count
        FROM runs r
        LEFT JOIN results res ON res.run_id = r.id
        GROUP BY r.id
        ORDER BY r.created_at DESC
        LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_run_results(run_id):
    import json
    conn = get_db()
    rows = conn.execute("SELECT data FROM results WHERE run_id=?", (run_id,)).fetchall()
    conn.close()
    return [json.loads(row["data"]) for row in rows]

if __name__ == "__main__":
    init_db()
