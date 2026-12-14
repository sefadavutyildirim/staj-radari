"""SQLite veritabanı katmanı: ilanlar, şirketler, başvurular ve gönderim günlüğü."""
from __future__ import annotations

from contextlib import contextmanager
import json
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Iterator

from . import config


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS opportunities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_name TEXT NOT NULL,
                title TEXT NOT NULL,
                source TEXT DEFAULT 'manuel',
                url TEXT DEFAULT '',
                location TEXT DEFAULT '',
                work_mode TEXT DEFAULT '',
                description TEXT DEFAULT '',
                company_type TEXT DEFAULT '',
                score REAL DEFAULT 0,
                score_reasons TEXT DEFAULT '[]',
                website TEXT DEFAULT '',
                found_emails TEXT DEFAULT '[]',
                selected_email TEXT DEFAULT '',
                status TEXT DEFAULT 'yeni',
                custom_cv_path TEXT DEFAULT '',
                draft_subject TEXT DEFAULT '',
                draft_body TEXT DEFAULT '',
                eml_path TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                sent_at TEXT DEFAULT '',
                followup_sent_at TEXT DEFAULT '',
                reply_snippet TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS send_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                opportunity_id INTEGER,
                recipient TEXT NOT NULL,
                subject TEXT NOT NULL,
                kind TEXT DEFAULT 'ilk',
                status TEXT NOT NULL,
                error_msg TEXT DEFAULT '',
                sent_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for field in ("score_reasons", "found_emails"):
        try:
            d[field] = json.loads(d.get(field) or "[]")
        except Exception:
            d[field] = []
    return d


def upsert_opportunity(item: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """İlan/şirket ekler; aynı şirket+başlık veya URL varsa günceller. (kayıt, yeni_mi) döner."""
    now = datetime.now().isoformat(timespec="seconds")
    company = (item.get("company_name") or "").strip()
    title = (item.get("title") or "Staj Başvurusu").strip()
    url = (item.get("url") or "").strip()

    with _connect() as conn:
        existing = None
        if url:
            existing = conn.execute(
                "SELECT * FROM opportunities WHERE url = ? AND url != ''",
                (url,),
            ).fetchone()
        if not existing:
            existing = conn.execute(
                "SELECT * FROM opportunities WHERE LOWER(company_name) = LOWER(?) AND LOWER(title) = LOWER(?)",
                (company, title),
            ).fetchone()

        if existing:
            opp_id = existing["id"]
            # Mevcut alanları koruyarak boş olanları doldur
            updates: dict[str, Any] = {"updated_at": now}
            for col in ("location", "work_mode", "description", "company_type", "website", "selected_email"):
                if item.get(col) and not existing[col]:
                    updates[col] = item[col]
            if item.get("score") is not None:
                updates["score"] = float(item["score"])
            if item.get("score_reasons") is not None:
                updates["score_reasons"] = json.dumps(item["score_reasons"], ensure_ascii=False)
            if item.get("found_emails"):
                updates["found_emails"] = json.dumps(item["found_emails"], ensure_ascii=False)

            set_clause = ", ".join(f"{k} = ?" for k in updates)
            conn.execute(
                f"UPDATE opportunities SET {set_clause} WHERE id = ?",
                [*updates.values(), opp_id],
            )
            conn.commit()
            row = conn.execute("SELECT * FROM opportunities WHERE id = ?", (opp_id,)).fetchone()
            return _row_to_dict(row), False

        cur = conn.execute(
            """
            INSERT INTO opportunities (
                company_name, title, source, url, location, work_mode, description,
                company_type, score, score_reasons, website, found_emails, selected_email,
                status, custom_cv_path, draft_subject, draft_body, eml_path, notes,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                company,
                title,
                item.get("source", "manuel"),
                url,
                item.get("location", ""),
                item.get("work_mode", ""),
                item.get("description", ""),
                item.get("company_type", ""),
                float(item.get("score", 0)),
                json.dumps(item.get("score_reasons") or [], ensure_ascii=False),
                item.get("website", ""),
                json.dumps(item.get("found_emails") or [], ensure_ascii=False),
                item.get("selected_email", ""),
                item.get("status", "yeni"),
                item.get("custom_cv_path", ""),
                item.get("draft_subject", ""),
                item.get("draft_body", ""),
                item.get("eml_path", ""),
                item.get("notes", ""),
                now,
                now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM opportunities WHERE id = ?", (cur.lastrowid,)).fetchone()
        return _row_to_dict(row), True


def get_opportunity(opp_id: int) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM opportunities WHERE id = ?", (opp_id,)).fetchone()
        return _row_to_dict(row) if row else None


def update_opportunity(opp_id: int, fields: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {
        "company_name",
        "title",
        "source",
        "url",
        "location",
        "work_mode",
        "description",
        "company_type",
        "score",
        "score_reasons",
        "website",
        "found_emails",
        "selected_email",
        "status",
        "custom_cv_path",
        "draft_subject",
        "draft_body",
        "eml_path",
        "notes",
        "sent_at",
        "followup_sent_at",
        "reply_snippet",
    }
    updates: dict[str, Any] = {}
    for k, v in fields.items():
        if k not in allowed:
            continue
        if k in ("score_reasons", "found_emails") and not isinstance(v, str):
            updates[k] = json.dumps(v, ensure_ascii=False)
        else:
            updates[k] = v

    if not updates:
        return get_opportunity(opp_id)

    updates["updated_at"] = datetime.now().isoformat(timespec="seconds")
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    with _connect() as conn:
        conn.execute(
            f"UPDATE opportunities SET {set_clause} WHERE id = ?",
            [*updates.values(), opp_id],
        )
        conn.commit()
        row = conn.execute("SELECT * FROM opportunities WHERE id = ?", (opp_id,)).fetchone()
        return _row_to_dict(row) if row else None


def delete_opportunity(opp_id: int) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM opportunities WHERE id = ?", (opp_id,))
        conn.commit()
        return cur.rowcount > 0


def list_opportunities(
    status: str | None = None,
    source: str | None = None,
    search: str | None = None,
    followup_days: int = 3,
) -> list[dict[str, Any]]:
    # 3+ gün önce gönderilip yanıt gelmeyenleri işaretle
    refresh_followup_statuses(followup_days=followup_days)

    query = "SELECT * FROM opportunities WHERE 1=1"
    params: list[Any] = []
    if status and status != "tumu":
        query += " AND status = ?"
        params.append(status)
    if source and source != "tumu":
        if source == "global":
            query += " AND source IN ('indeed', 'glassdoor', 'google', 'remotive/global', 'indeed/global')"
        else:
            query += " AND source = ?"
            params.append(source)
    if search:
        like = f"%{search.strip()}%"
        query += " AND (company_name LIKE ? OR title LIKE ? OR location LIKE ? OR selected_email LIKE ?)"
        params.extend([like, like, like, like])
    query += " ORDER BY score DESC, updated_at DESC"

    with _connect() as conn:
        rows = conn.execute(query, params).fetchall()
        return [_row_to_dict(r) for r in rows]


def get_source_counts() -> dict[str, int]:
    with _connect() as conn:
        rows = conn.execute("SELECT source, COUNT(*) AS cnt FROM opportunities GROUP BY source").fetchall()
    counts: dict[str, int] = {}
    for r in rows:
        src = (r["source"] or "manuel").lower()
        if src in ("indeed", "glassdoor", "google", "remotive/global", "indeed/global"):
            counts["global"] = counts.get("global", 0) + int(r["cnt"])
        else:
            counts[src] = counts.get(src, 0) + int(r["cnt"])
    return counts


def refresh_followup_statuses(followup_days: int = 3) -> int:
    cutoff = (datetime.now() - timedelta(days=max(1, followup_days))).isoformat(timespec="seconds")
    with _connect() as conn:
        cur = conn.execute(
            """
            UPDATE opportunities
            SET status = 'takip_gerekli'
            WHERE status = 'gonderildi'
              AND sent_at != ''
              AND sent_at <= ?
            """,
            (cutoff,),
        )
        conn.commit()
        return cur.rowcount


def log_send(
    opportunity_id: int | None,
    recipient: str,
    subject: str,
    kind: str,
    status: str,
    error_msg: str = "",
) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO send_log (opportunity_id, recipient, subject, kind, status, error_msg, sent_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (opportunity_id, recipient, subject, kind, status, error_msg, now),
        )
        conn.commit()


def count_sent_today() -> int:
    today_prefix = datetime.now().strftime("%Y-%m-%d")
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM send_log WHERE status = 'ok' AND kind != 'test' AND sent_at LIKE ?",
            (f"{today_prefix}%",),
        ).fetchone()
        return int(row["cnt"]) if row else 0


def has_sent_to_email(email_addr: str) -> bool:
    if not email_addr:
        return False
    with _connect() as conn:
        row = conn.execute(
            "SELECT id FROM send_log WHERE LOWER(recipient) = LOWER(?) AND status = 'ok' AND kind = 'ilk' LIMIT 1",
            (email_addr.strip(),),
        ).fetchone()
        return row is not None


def get_dashboard_stats(followup_days: int = 3) -> dict[str, Any]:
    refresh_followup_statuses(followup_days=followup_days)
    with _connect() as conn:
        rows = conn.execute("SELECT status, selected_email, score FROM opportunities").fetchall()

    total = len(rows)
    with_email = sum(1 for r in rows if (r["selected_email"] or "").strip())
    high_score = sum(1 for r in rows if (r["score"] or 0) >= 3.8)
    by_status: dict[str, int] = {}
    for r in rows:
        st = r["status"] or "yeni"
        by_status[st] = by_status.get(st, 0) + 1

    sent_total = (
        by_status.get("gonderildi", 0)
        + by_status.get("takip_gerekli", 0)
        + by_status.get("takip_gonderildi", 0)
        + by_status.get("yanit_geldi", 0)
        + by_status.get("mulakat", 0)
        + by_status.get("teklif", 0)
    )
    replies = (
        by_status.get("yanit_geldi", 0)
        + by_status.get("mulakat", 0)
        + by_status.get("teklif", 0)
    )
    return {
        "total": total,
        "with_email": with_email,
        "high_score": high_score,
        "drafts": by_status.get("taslak", 0),
        "sent_today": count_sent_today(),
        "sent_total": sent_total,
        "followup_due": by_status.get("takip_gerekli", 0),
        "replies": replies,
        "interviews": by_status.get("mulakat", 0) + by_status.get("teklif", 0),
        "by_status": by_status,
    }
