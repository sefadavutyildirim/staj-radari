"""SQLite veritabanı katmanı: ilanlar, şirketler, başvurular ve gönderim günlüğü."""
from __future__ import annotations

from contextlib import contextmanager
import json
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Iterator

from . import config


BASVURU_YOLLARI = ("mail", "form", "ilan", "diger")
# Tek ölçüt: hazırlık aşamasını geçmiş kayıt başvurulmuştur ("red" yalnız başvuru tarihi varsa)
BASVURULMUS = "(status NOT IN ('yeni', 'taslak', 'red') OR (status = 'red' AND sent_at != ''))"
MAIL_GITMIS = "SELECT opportunity_id FROM send_log WHERE status = 'ok' AND kind = 'ilk' AND opportunity_id IS NOT NULL"


def basvuruldu_mu(opp: dict[str, Any]) -> bool:
    durum = opp.get("status") or "yeni"
    return durum not in ("yeni", "taslak", "red") or (durum == "red" and bool(opp.get("sent_at")))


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
        # Eski veritabanlarına başvuru listesi alanını ekle
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(opportunities)")}
        if "basvuru" not in cols:
            conn.execute("ALTER TABLE opportunities ADD COLUMN basvuru TEXT DEFAULT ''")
        if "basvuru_yolu" not in cols:
            conn.execute("ALTER TABLE opportunities ADD COLUMN basvuru_yolu TEXT DEFAULT ''")
            # Eski kayıtlar: önce özel listedeki yol bilgisi, sonra gönderim günlüğü
            for r in conn.execute("SELECT id, basvuru FROM opportunities WHERE basvuru LIKE '%basvuru_yolu%'").fetchall():
                yol = json.loads(r["basvuru"]).get("basvuru_yolu", "")
                conn.execute("UPDATE opportunities SET basvuru_yolu = ? WHERE id = ?", (yol, r["id"]))
            conn.execute(
                f"UPDATE opportunities SET basvuru_yolu = 'mail' WHERE basvuru_yolu = '' AND {BASVURULMUS} AND id IN ({MAIL_GITMIS})"
            )
        for sutun in ("yanitlar", "durum_at"):  # şirketten gelen mailler; durumu elle son değiştirdiğin an
            if sutun not in cols:
                conn.execute(f"ALTER TABLE opportunities ADD COLUMN {sutun} TEXT DEFAULT ''")
        conn.commit()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    for field in ("score_reasons", "found_emails", "yanitlar"):
        try:
            d[field] = json.loads(d.get(field) or "[]")
        except Exception:
            d[field] = []
    try:
        d["basvuru"] = json.loads(d.get("basvuru") or "{}")
    except Exception:
        d["basvuru"] = {}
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
        "basvuru",
        "basvuru_yolu",
        "yanitlar",
        "durum_at",
    }
    updates: dict[str, Any] = {}
    for k, v in fields.items():
        if k not in allowed:
            continue
        if k in ("score_reasons", "found_emails", "basvuru", "yanitlar") and not isinstance(v, str):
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
    if status == "basvurulmamis":
        query += f" AND NOT {BASVURULMUS} AND status != 'red'"
    elif status == "ilgilenmiyorum":
        query += " AND status = 'red' AND sent_at = ''"
    elif status and status != "tumu":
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


def list_applications(followup_days: int = 3) -> list[dict[str, Any]]:
    """Başvurulmuş bütün kayıtlar, en yeni üstte. Gerçekten mail gitmiş kayıt geri alınamaz."""
    refresh_followup_statuses(followup_days=followup_days)
    with _connect() as conn:
        rows = conn.execute(f"SELECT * FROM opportunities WHERE {BASVURULMUS} ORDER BY sent_at DESC, id DESC").fetchall()
        gitmis = {r[0] for r in conn.execute(MAIL_GITMIS)}
    return [{**_row_to_dict(r), "geri_alinabilir": r["id"] not in gitmis} for r in rows]


def mark_applied(opp_id: int, yol: str, tarih: str) -> dict[str, Any] | None:
    return update_opportunity(opp_id, {"status": "gonderildi", "sent_at": f"{tarih}T00:00:00", "basvuru_yolu": yol})


def undo_applied(opp_id: int) -> dict[str, Any] | None:
    """Elle konmuş işareti kaldırır; mail gitmiş kayıtta None döner."""
    opp = next((o for o in list_applications() if o["id"] == opp_id), None)
    if not opp or not opp["geri_alinabilir"]:
        return None
    return update_opportunity(
        opp_id,
        {"status": "taslak" if opp["draft_body"] else "yeni", "sent_at": "", "followup_sent_at": "", "reply_snippet": "", "basvuru_yolu": "", "yanitlar": [], "durum_at": ""},
    )


def list_basvuru(followup_days: int = 3) -> list[dict[str, Any]]:
    """Başvuru sayfasındaki kayıtlar: uygunluk grubu, sonra Anadolu yakası, sonra uzaklık."""
    refresh_followup_statuses(followup_days=followup_days)
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM opportunities WHERE basvuru IS NOT NULL AND basvuru != ''").fetchall()
    return sorted((_row_to_dict(r) for r in rows), key=basvuru_sirasi)


def basvuru_grubu(puan: float) -> int:
    return 0 if puan >= 75 else 1 if puan >= 60 else 2


def basvuru_sirasi(opp: dict[str, Any]) -> tuple:
    b = opp.get("basvuru") or {}
    puan = sum(b.get("puan") or [0])
    km = b.get("km")
    yaka = {"anadolu": 0, "belirsiz": 1}.get(b.get("yaka", ""), 2)
    return basvuru_grubu(puan), yaka, 999 if km is None else km, -puan


def get_source_counts(basvurulmamis: bool = False) -> dict[str, int]:
    kosul = f"WHERE NOT {BASVURULMUS} AND status != 'red'" if basvurulmamis else ""
    with _connect() as conn:
        rows = conn.execute(f"SELECT source, COUNT(*) AS cnt FROM opportunities {kosul} GROUP BY source").fetchall()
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
    sent_at: str = "",
) -> None:
    now = sent_at or datetime.now().isoformat(timespec="seconds")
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
        # Başvurularım sayfasıyla aynı sayı çıksın: olumsuz yanıt da başvurudur, "ilgilenmiyorum" değildir
        sent_total = conn.execute(f"SELECT COUNT(*) FROM opportunities WHERE {BASVURULMUS}").fetchone()[0]
        olumsuz = conn.execute("SELECT COUNT(*) FROM opportunities WHERE status = 'red' AND sent_at != ''").fetchone()[0]

    total = len(rows)
    with_email = sum(1 for r in rows if (r["selected_email"] or "").strip())
    high_score = sum(1 for r in rows if (r["score"] or 0) >= 3.8)
    by_status: dict[str, int] = {}
    for r in rows:
        st = r["status"] or "yeni"
        by_status[st] = by_status.get(st, 0) + 1

    replies = (
        by_status.get("yanit_geldi", 0)
        + by_status.get("mulakat", 0)
        + by_status.get("teklif", 0)
        + olumsuz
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
