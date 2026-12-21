"""Статистика по записям для админ-панели."""
from __future__ import annotations

from datetime import date, timedelta, datetime, time, timezone

import aiosqlite

from .db import DB_PATH


async def get_stats_for_period(date_from: str, date_to: str) -> dict:
    """Возвращает агрегированную статистику за период [date_from, date_to] включительно."""
    start = f"{date_from} 00:00"
    end_date = date.fromisoformat(date_to) + timedelta(days=1)
    end = f"{end_date.isoformat()} 00:00"

    result = {
        "total": 0,
        "confirmed_completed": 0,
        "pending": 0,
        "cancelled": 0,
        "no_show": 0,
        "revenue": 0,
        "by_source": {},
        "by_service": [],
        "by_master": {},
    }

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        async with db.execute(
            """
            SELECT status, COUNT(*) AS cnt, COALESCE(SUM(service_price), 0) AS rev
            FROM bookings
            WHERE start_time >= ? AND start_time < ?
            GROUP BY status
            """,
            (start, end),
        ) as cur:
            for row in await cur.fetchall():
                st = row["status"]
                cnt = row["cnt"]
                rev = row["rev"] or 0
                result["total"] += cnt
                if st == "pending":
                    result["pending"] += cnt
                elif st in ("confirmed", "completed"):
                    result["confirmed_completed"] += cnt
                    result["revenue"] += rev
                elif st == "cancelled":
                    result["cancelled"] += cnt
                elif st == "no_show":
                    result["no_show"] += cnt
                elif st == "completed":
                    result["confirmed_completed"] += cnt
                    result["revenue"] += rev

        async with db.execute(
            """
            SELECT source, COUNT(*) AS cnt
            FROM bookings
            WHERE start_time >= ? AND start_time < ?
            GROUP BY source
            """,
            (start, end),
        ) as cur:
            result["by_source"] = {row["source"] or "unknown": row["cnt"] for row in await cur.fetchall()}

        async with db.execute(
            """
            SELECT COALESCE(service_name, service) AS sname,
                   COUNT(*) AS cnt,
                   COALESCE(SUM(service_price), 0) AS rev
            FROM bookings
            WHERE start_time >= ? AND start_time < ?
              AND status IN ('confirmed', 'completed')
            GROUP BY sname
            ORDER BY cnt DESC
            LIMIT 5
            """,
            (start, end),
        ) as cur:
            result["by_service"] = [
                {"name": row["sname"], "count": row["cnt"], "revenue": row["rev"] or 0}
                for row in await cur.fetchall()
            ]

        async with db.execute(
            """
            SELECT master, COUNT(*) AS cnt, COALESCE(SUM(service_price), 0) AS rev
            FROM bookings
            WHERE start_time >= ? AND start_time < ?
              AND status IN ('confirmed', 'completed')
            GROUP BY master
            ORDER BY cnt DESC
            """,
            (start, end),
        ) as cur:
            result["by_master"] = {
                row["master"]: {"count": row["cnt"], "revenue": row["rev"] or 0}
                for row in await cur.fetchall()
            }

    return result
