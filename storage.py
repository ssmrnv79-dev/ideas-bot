import csv
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from config import KB_DIR

DB_FILE = "bot.db"


@contextmanager
def _conn():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS themes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            niche TEXT,
            theme TEXT NOT NULL,
            segment TEXT,
            rubric TEXT,
            source TEXT,
            status TEXT DEFAULT 'new',
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT,
            user_id INTEGER,
            theme_id INTEGER,
            theme TEXT,
            segment TEXT,
            rubric TEXT,
            headline TEXT,
            post TEXT,
            decision TEXT
        );

        CREATE TABLE IF NOT EXISTS pending (
            user_id INTEGER,
            theme_id INTEGER,
            idx INTEGER,
            theme TEXT,
            segment TEXT,
            rubric TEXT,
            headline TEXT,
            post TEXT,
            PRIMARY KEY (user_id, theme_id, idx)
        );
        """)
    _seed_from_csv()


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        lines = [l for l in f if not l.startswith("#")]
    return list(csv.DictReader(lines))


def _seed_from_csv():
    """Загружает темы из topics.csv в БД, если банк пуст."""
    with _conn() as c:
        count = c.execute("SELECT COUNT(*) FROM themes").fetchone()[0]
        if count > 0:
            return
        for row in _read_csv(KB_DIR / "topics.csv"):
            c.execute(
                "INSERT INTO themes (niche, theme, segment, rubric, source, status, created_at) "
                "VALUES (?, ?, ?, ?, 'csv', 'new', ?)",
                (row.get("niche"), row.get("theme"), row.get("segment"),
                 row.get("rubric"), datetime.utcnow().isoformat()),
            )


# ---------- Банк тем ----------

def add_theme(theme: str, niche: str, segment: str, rubric: str, source: str) -> dict:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO themes (niche, theme, segment, rubric, source, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, 'new', ?)",
            (niche, theme, segment, rubric, source, datetime.utcnow().isoformat()),
        )
        return {"id": cur.lastrowid, "niche": niche, "theme": theme,
                "segment": segment, "rubric": rubric, "status": "new"}


def get_themes(niche: str | None = None, segment: str | None = None,
               rubric: str | None = None, status: str = "new",
               limit: int = 50) -> list[dict]:
    q = "SELECT * FROM themes WHERE status = ?"
    params = [status]
    if niche:
        q += " AND niche = ?"
        params.append(niche)
    if segment:
        q += " AND segment = ?"
        params.append(segment)
    if rubric:
        q += " AND rubric = ?"
        params.append(rubric)
    q += " ORDER BY id LIMIT ?"
    params.append(limit)
    with _conn() as c:
        return [dict(r) for r in c.execute(q, params).fetchall()]


def get_theme(theme_id: int) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM themes WHERE id = ?", (theme_id,)).fetchone()
        return dict(row) if row else None


def mark_theme(theme_id: int, status: str):
    with _conn() as c:
        c.execute("UPDATE themes SET status = ? WHERE id = ?", (status, theme_id))


def used_themes_text(limit: int = 30) -> str:
    with _conn() as c:
        rows = c.execute(
            "SELECT theme FROM themes WHERE status != 'new' ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return "; ".join(r["theme"] for r in rows) if rows else "нет"


# ---------- Pending ----------

def save_pending(user_id: int, theme_id: int, idx: int, theme: str,
                 segment: str, rubric: str, headline: str):
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO pending "
            "(user_id, theme_id, idx, theme, segment, rubric, headline, post) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
            (user_id, theme_id, idx, theme, segment, rubric, headline),
        )


def get_pending(user_id: int, theme_id: int, idx: int) -> dict | None:
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM pending WHERE user_id = ? AND theme_id = ? AND idx = ?",
            (user_id, theme_id, idx),
        ).fetchone()
        return dict(row) if row else None


def update_pending_headline(user_id: int, theme_id: int, idx: int, headline: str):
    with _conn() as c:
        c.execute(
            "UPDATE pending SET headline = ?, post = NULL "
            "WHERE user_id = ? AND theme_id = ? AND idx = ?",
            (headline, user_id, theme_id, idx),
        )


def update_pending_post(user_id: int, theme_id: int, idx: int, post: str):
    with _conn() as c:
        c.execute(
            "UPDATE pending SET post = ? WHERE user_id = ? AND theme_id = ? AND idx = ?",
            (post, user_id, theme_id, idx),
        )


# ---------- Решения ----------

def log_decision(user_id: int, theme_id: int, theme: str, segment: str,
                 rubric: str, headline: str, post: str, decision: str):
    with _conn() as c:
        c.execute(
            "INSERT INTO decisions "
            "(ts, user_id, theme_id, theme, segment, rubric, headline, post, decision) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.utcnow().isoformat(), user_id, theme_id, theme,
             segment, rubric, headline, post, decision),
        )


def get_stats() -> dict:
    with _conn() as c:
        total = c.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
        taken = c.execute(
            "SELECT COUNT(*) FROM decisions WHERE decision = 'taken'"
        ).fetchone()[0]
        by_segment, by_rubric = {}, {}
        for row in c.execute(
            "SELECT segment, COUNT(*) total, "
            "SUM(CASE WHEN decision='taken' THEN 1 ELSE 0 END) taken "
            "FROM decisions GROUP BY segment"
        ):
            by_segment[row["segment"] or "—"] = {"total": row["total"],
                                                  "taken": row["taken"] or 0}
        for row in c.execute(
            "SELECT rubric, COUNT(*) total, "
            "SUM(CASE WHEN decision='taken' THEN 1 ELSE 0 END) taken "
            "FROM decisions GROUP BY rubric"
        ):
            by_rubric[row["rubric"] or "—"] = {"total": row["total"],
                                                "taken": row["taken"] or 0}
    return {
        "total": total, "taken": taken, "rejected": total - taken,
        "take_rate": round(taken / total * 100, 1) if total else 0.0,
        "by_segment": by_segment, "by_rubric": by_rubric,
    }


# ---------- База знаний (CSV) ----------

def get_hashtags(platform: str | None = None,
                 category: str | None = None) -> list[str]:
    rows = _read_csv(KB_DIR / "hashtags.csv")
    result = []
    for r in rows:
        if platform and r.get("platform") != platform:
            continue
        if category and r.get("category") != category:
            continue
        result.append(r.get("hashtags", ""))
    return result


def get_cta(type_: str | None = None) -> list[str]:
    rows = _read_csv(KB_DIR / "cta.csv")
    if type_:
        rows = [r for r in rows if r.get("type") == type_]
    return [r.get("text", "") for r in rows]