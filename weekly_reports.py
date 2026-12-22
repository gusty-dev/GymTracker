"""Weekly attendance summaries for the Telegram bot."""
import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from telegram.error import BadRequest, Forbidden, TelegramError

logger = logging.getLogger(__name__)


def weekly_counts(db, user_id, monday):
    last_start = (monday - timedelta(days=7)).isoformat()
    prior_start = (monday - timedelta(days=14)).isoformat()
    row = db.execute(
        """SELECT COUNT(DISTINCT CASE WHEN workout_date >= ? THEN workout_date END) AS last_week,
                  COUNT(DISTINCT CASE WHEN workout_date < ? THEN workout_date END) AS prior_week
           FROM workouts WHERE user_id = ? AND workout_date >= ? AND workout_date < ?""",
        (last_start, last_start, user_id, prior_start, monday.isoformat()),
    ).fetchone()
    return row["last_week"], row["prior_week"]


def claim_weekly_reports(now=None):
    from app import app, get_db

    now = now or datetime.now(timezone.utc)
    now_ms = int(now.timestamp() * 1000)
    reports = []
    with app.app_context():
        db = get_db()
        users = db.execute(
            "SELECT user_id, timezone FROM reminder_preferences WHERE weekly_enabled = 1"
        ).fetchall()
        for user in users:
            try:
                zone = ZoneInfo(user["timezone"] or "UTC")
            except (ZoneInfoNotFoundError, ValueError):
                zone = timezone.utc
            local = now.astimezone(zone)
            # Send on Monday after 09:00; allow Tuesday for a stopped bot to catch up.
            if not (local.weekday() == 0 and local.hour >= 9 or local.weekday() == 1):
                continue
            monday = local.date() - timedelta(days=local.weekday())
            last_week, prior_week = weekly_counts(db, user["user_id"], monday)
            if last_week == prior_week == 0:
                continue
            week_key = monday.isoformat()
            db.execute(
                "INSERT OR IGNORE INTO weekly_report_deliveries(user_id, week_start) VALUES (?, ?)",
                (user["user_id"], week_key),
            )
            claimed = db.execute(
                """UPDATE weekly_report_deliveries SET next_attempt_ms = ?
                   WHERE user_id = ? AND week_start = ? AND sent = 0 AND next_attempt_ms <= ?""",
                (now_ms + 120000, user["user_id"], week_key, now_ms),
            ).rowcount
            if claimed:
                reports.append((user["user_id"], week_key, last_week, prior_week))
        db.commit()
    return reports


def finish_weekly_report(user_id, week_key, retry=False):
    from app import app, get_db

    with app.app_context():
        db = get_db()
        if retry:
            db.execute(
                "UPDATE weekly_report_deliveries SET next_attempt_ms = ? WHERE user_id = ? AND week_start = ? AND sent = 0",
                (int(time.time() * 1000) + 300000, user_id, week_key),
            )
        else:
            db.execute("UPDATE weekly_report_deliveries SET sent = 1 WHERE user_id = ? AND week_start = ?",
                       (user_id, week_key))
        db.commit()


def weekly_report_text(last_week, prior_week):
    if last_week == prior_week == 0:
        return None
    if last_week == 0:
        return f"На прошлой неделе не было записей тренировок 😔\nНеделей раньше: {prior_week} дн. с тренировками."
    difference = last_week - prior_week
    change = ("Посещений больше. Так держать! 💪" if difference > 0 else
              "Посещений меньше. Всё получится, продолжай в своём темпе 🙂"
              if difference < 0 else "Посещений столько же, как и на прошлой неделе. Отлично! 🙂")
    return (f"📅 Итоги недели\nНа прошлой неделе: {last_week} дн. с тренировками.\n"
            f"Неделей раньше: {prior_week}. {change}")


async def run_weekly_reports(bot):
    while True:
        try:
            for user_id, week_key, last_week, prior_week in await asyncio.to_thread(claim_weekly_reports):
                try:
                    await bot.send_message(chat_id=int(user_id), text=weekly_report_text(last_week, prior_week))
                except (Forbidden, BadRequest):
                    await asyncio.to_thread(finish_weekly_report, user_id, week_key)
                except TelegramError:
                    await asyncio.to_thread(finish_weekly_report, user_id, week_key, True)
                else:
                    await asyncio.to_thread(finish_weekly_report, user_id, week_key)
        except Exception as error:
            logger.warning("Weekly report worker failed: %s", type(error).__name__)
        await asyncio.sleep(60)
