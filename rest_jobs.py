"""Deliver due rest reminders from the bot process."""
import asyncio
import logging
import time

from telegram.error import BadRequest, Forbidden, TelegramError

logger = logging.getLogger(__name__)


def initialize_jobs():
    from app import app, init_db

    with app.app_context():
        init_db()


def claim_due_jobs():
    from app import app, get_db

    now = int(time.time() * 1000)
    with app.app_context():
        db = get_db()
        rows = db.execute(
            "SELECT user_id, job_id FROM rest_jobs WHERE deadline_ms <= ? AND next_attempt_ms <= ? LIMIT 100",
            (now, now),
        ).fetchall()
        jobs = []
        for row in rows:
            changed = db.execute(
                "UPDATE rest_jobs SET next_attempt_ms = ? WHERE user_id = ? AND job_id = ? AND next_attempt_ms <= ?",
                (now + 60000, row["user_id"], row["job_id"], now),
            ).rowcount
            if changed:
                jobs.append((row["user_id"], row["job_id"]))
        db.commit()
        return jobs


def finish_job(user_id, job_id):
    from app import app, get_db

    with app.app_context():
        db = get_db()
        db.execute("DELETE FROM rest_jobs WHERE user_id = ? AND job_id = ?", (user_id, job_id))
        db.commit()


async def run_rest_worker(bot):
    while True:
        try:
            jobs = await asyncio.to_thread(claim_due_jobs)
            for user_id, job_id in jobs:
                try:
                    await bot.send_message(chat_id=int(user_id), text="⏱ Время отдыха завершено.")
                except (Forbidden, BadRequest):
                    await asyncio.to_thread(finish_job, user_id, job_id)
                except TelegramError as error:
                    logger.warning("Rest reminder delivery failed: %s", type(error).__name__)
                else:
                    await asyncio.to_thread(finish_job, user_id, job_id)
        except Exception as error:
            logger.warning("Rest worker failed: %s", type(error).__name__)
        await asyncio.sleep(1)
