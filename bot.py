import os
import asyncio
from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, ContextTypes
from rest_jobs import initialize_jobs, run_rest_worker

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBAPP_URL = os.getenv("WEBAPP_URL")
rest_worker = None


async def start_rest_worker(application):
    global rest_worker
    await asyncio.to_thread(initialize_jobs)
    rest_worker = asyncio.create_task(run_rest_worker(application.bot))


async def stop_rest_worker(application):
    if rest_worker:
        rest_worker.cancel()
        try:
            await rest_worker
        except asyncio.CancelledError:
            pass


async def start(update, context: ContextTypes.DEFAULT_TYPE):
    if not WEBAPP_URL:
        await update.message.reply_text("Mini App пока не настроен. Задайте WEBAPP_URL в .env.")
        return
    keyboard = [[InlineKeyboardButton("Открыть GymTracker", web_app=WebAppInfo(url=WEBAPP_URL))]]
    await update.message.reply_text(
         "Записывайте тренировки и следите за историей.",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


def main():
    if not BOT_TOKEN:
        raise SystemExit("Укажите BOT_TOKEN в .env")
    application = Application.builder().token(BOT_TOKEN).post_init(start_rest_worker).post_stop(stop_rest_worker).build()
    application.add_handler(CommandHandler("start", start))
    application.run_polling()


if __name__ == "__main__":
    main()
