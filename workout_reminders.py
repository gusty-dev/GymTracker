"""Scheduled Telegram reminders for days with planned exercises."""
import asyncio
import logging
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from telegram.error import BadRequest, Forbidden, TelegramError

logger = logging.getLogger(__name__)
SEND_HOURS = {"morning": 9, "evening": 18}


def due_reminders(now=None):
    from app import app, get_db
    from exercise_catalog import EXERCISE_CATEGORIES

    now = now or datetime.now(timezone.utc)
    names = {category["id"]: category["name"].lower() for category in EXERCISE_CATEGORIES}
    with app.app_context():
        db = get_db()
        rows = db.execute(
            """SELECT p.user_id, p.weekday, p.category, r.timezone, r.period
               FROM planned_exercises p
               JOIN reminder_preferences r ON r.user_id = p.user_id
               WHERE r.enabled = 1
               ORDER BY p.user_id, p.weekday, p.position, p.id"""
        ).fetchall()
        candidates = {}
        for row in rows:
            try:
                zone = ZoneInfo(row["timezone"] or "UTC")
            except (ZoneInfoNotFoundError, ValueError):
                zone = timezone.utc
            local = now.astimezone(zone)
            hour = SEND_HOURS.get(row["period"] or "morning", 9)
            if row["weekday"] != local.weekday() or not hour <= local.hour < hour + 3:
                continue
            key = (row["user_id"], local.date().isoformat())
            muscles = candidates.setdefault(key, [])
            name = names.get(row["category"])
            if name and name not in muscles:
                muscles.append(name)

        claimed = []
        now_ms = int(now.timestamp() * 1000)
        for (user_id, local_date), muscles in candidates.items():
            if not muscles:
                continue
            db.execute(
                "INSERT OR IGNORE INTO reminder_deliveries(user_id, local_date) VALUES (?, ?)",
                (user_id, local_date),
            )
            changed = db.execute(
                """UPDATE reminder_deliveries SET next_attempt_ms = ?
                   WHERE user_id = ? AND local_date = ? AND sent = 0 AND next_attempt_ms <= ?""",
                (now_ms + 120000, user_id, local_date, now_ms),
            ).rowcount
            if changed:
                claimed.append((user_id, local_date, muscles))
        db.commit()
    return claimed


def finish_reminder(user_id, local_date, retry=False):
    from app import app, get_db

    with app.app_context():
        db = get_db()
        if retry:
            db.execute(
                "UPDATE reminder_deliveries SET next_attempt_ms = ? WHERE user_id = ? AND local_date = ? AND sent = 0",
                (int(time.time() * 1000) + 300000, user_id, local_date),
            )
        else:
            db.execute("UPDATE reminder_deliveries SET sent = 1 WHERE user_id = ? AND local_date = ?",
                       (user_id, local_date))
        db.commit()


def reminder_text(muscles):
    groups = muscles[0] if len(muscles) == 1 else ", ".join(muscles[:-1]) + " и " + muscles[-1]
    return f"🏋️ Сегодня по плану: {groups}. Загляни в GymTracker, чтобы посмотреть упражнения."


async def run_workout_reminders(bot):
    while True:
        try:
            for user_id, local_date, muscles in await asyncio.to_thread(due_reminders):
                try:
                    await bot.send_message(chat_id=int(user_id), text=reminder_text(muscles))
                except (Forbidden, BadRequest):
                    await asyncio.to_thread(finish_reminder, user_id, local_date)
                except TelegramError:
                    await asyncio.to_thread(finish_reminder, user_id, local_date, True)
                else:
                    await asyncio.to_thread(finish_reminder, user_id, local_date)
        except Exception as error:
            logger.warning("Workout reminder worker failed: %s", type(error).__name__)
        await asyncio.sleep(60)
