PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    msg_id TEXT NOT NULL,
    msg_type TEXT NOT NULL,
    tick INTEGER,
    reply_to TEXT,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_type ON messages(msg_type);
CREATE INDEX IF NOT EXISTS idx_messages_msg_id ON messages(msg_id);

CREATE TABLE IF NOT EXISTS model_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    call_group_id TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    model_key TEXT NOT NULL,
    prompt_tokens INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    wall_s REAL NOT NULL,
    schema_ok INTEGER NOT NULL,
    outcome TEXT NOT NULL,
    trimmed_fields TEXT NOT NULL,
    stripped_chars INTEGER NOT NULL,
    prompt_json TEXT NOT NULL,
    raw_response TEXT NOT NULL,
    parsed_json TEXT,
    error_text TEXT
);
CREATE INDEX IF NOT EXISTS idx_model_calls_group ON model_calls(call_group_id);

CREATE TABLE IF NOT EXISTS world_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    tick INTEGER,
    tps REAL,
    entities INTEGER,
    loaded_chunks INTEGER,
    players INTEGER,
    dynasties INTEGER,
    jvm_used_mb REAL
);