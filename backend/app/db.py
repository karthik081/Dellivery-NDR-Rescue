import json, sqlite3
from contextlib import contextmanager
from .config import settings

@contextmanager
def connect():
    conn = sqlite3.connect(settings.database_path, timeout=20)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS conversations (
          id TEXT PRIMARY KEY, awb TEXT NOT NULL, brand TEXT, reason_code TEXT,
          language TEXT, status TEXT NOT NULL DEFAULT 'open', outcome TEXT,
          opted_out INTEGER NOT NULL DEFAULT 0, human_takeover INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL, shipment_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
          id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT NOT NULL,
          sender TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS timeline (
          id INTEGER PRIMARY KEY AUTOINCREMENT, awb TEXT NOT NULL,
          conversation_id TEXT, event_type TEXT NOT NULL, detail_json TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS actions (
          idempotency_key TEXT PRIMARY KEY, awb TEXT NOT NULL, action TEXT NOT NULL,
          result_json TEXT, status TEXT NOT NULL, created_at TEXT NOT NULL
        );
        ''')

def add_timeline(awb, event_type, detail, conversation_id=None):
    from datetime import datetime, timezone
    with connect() as c:
        c.execute('INSERT INTO timeline(awb,conversation_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?)',
                  (awb, conversation_id, event_type, json.dumps(detail, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
