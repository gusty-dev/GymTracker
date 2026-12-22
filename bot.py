import os
import asyncio
from datetime import date
from dotenv import load_dotenv
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.constants import ChatType
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes
from rest_jobs import initialize_jobs, run_rest_worker
from bot_reports import all_time_stats, last_workout, visit_count, weekly_plan, workout_csv
from workout_reminders import run_workout_reminders
from weekly_reports import run_weekly_reports

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBAPP_URL = os.getenv("WEBAPP_URL")
rest_worker = None
workout_worker = None
weekly_worker = None
WEEKDAYS = ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье")


async def start_rest_worker(application):
    global rest_worker, workout_worker, weekly_worker
    await asyncio.to_thread(initialize_jobs)
    rest_worker = asyncio.create_task(run_rest_worker(application.bot))
    workout_worker = asyncio.create_task(run_workout_reminders(application.bot))
    weekly_worker = asyncio.create_task(run_weekly_reports(application.bot))
    await application.bot.set_my_commands([
        BotCommand("start", "Открыть GymTracker"),
        BotCommand("history", "Посещения за 7 дней"),
        BotCommand("progress", "Экспорт истории в CSV"),
        BotCommand("plan", "План на неделю"),
        BotCommand("last", "Последняя тренировка"),
        BotCommand("stats", "Статистика за всё время"),
        BotCommand("today", "Упражнения на сегодня"),
        BotCommand("help", "Список команд"),
    ])


async def stop_rest_worker(application):
    tasks = [task for task in (rest_worker, workout_worker, weekly_worker) if task]
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


async def start(update, context: ContextTypes.DEFAULT_TYPE):
    if not WEBAPP_URL:
        await update.message.reply_text("Mini App пока не настроен. Задайте WEBAPP_URL в .env.")
        return
    keyboard = [[InlineKeyboardButton("Открыть GymTracker", web_app=WebAppInfo(url=WEBAPP_URL))]]
    await update.message.reply_text(
         "Записывайте тренировки и следите за историей.",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def require_private_chat(update):
    if update.effective_chat and update.effective_chat.type == ChatType.PRIVATE:
        return True
    if update.effective_message:
        await update.effective_message.reply_text("Открой личный чат с ботом для просмотра истории.")
    return False


async def history(update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_private_chat(update):
        return
    total, first, last = await asyncio.to_thread(visit_count, update.effective_user.id)
    await update.effective_message.reply_text(
        f"Посещения зала за последние 7 дней ({first} — {last}): {total}.\n"
        "Каждый день с записью считается одним посещением."
    )


async def progress(update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_private_chat(update):
        return
    keyboard = [[
        InlineKeyboardButton("За неделю", callback_data="progress:7"),
        InlineKeyboardButton("За месяц", callback_data="progress:30"),
    ]]
    await update.effective_message.reply_text(
        "За какой период выгрузить историю в CSV?",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def export_progress(update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not update.effective_chat or update.effective_chat.type != ChatType.PRIVATE:
        await query.answer("Экспорт доступен в личном чате.", show_alert=True)
        return
    days = int(query.data.split(":")[1])
    await query.answer("Готовлю CSV")
    document = await asyncio.to_thread(workout_csv, update.effective_user.id, days)
    if document is None:
        await context.bot.send_message(update.effective_chat.id, "За этот период записей пока нет.")
        return
    await context.bot.send_document(
        chat_id=update.effective_chat.id,
        document=document,
        filename=f"gymtracker-{days}-days.csv",
        caption=f"История тренировок за последние {days} дней.",
    )
async def help_command(update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "Команды GymTracker\n\n"
        "/start — открыть приложение.\n"
        "/history — число посещений за последние 7 дней.\n"
        "/progress — скачать историю в CSV за неделю или месяц.\n"
        "/plan — план на неделю.\n"
        "/last — последняя записанная тренировка.\n"
        "/stats — общая статистика.\n"
        "/today — упражнения из плана на сегодня.\n"
        "/help — показать этот список."
    )
def format_weight(weight):
    return f"{float(weight):g}".replace(".", ",")


def plan_line(item):
    sets = item["sets"]
    targets = ", ".join(f'{s["reps"]} × {format_weight(s["weight"])} кг' for s in sets)
    return f'• {item["name"]}' + (f" ({targets})" if targets else "")


async def reply_lines(message, lines):
    text = ""
    for line in lines:
        for offset in range(0, max(1, len(line)), 3500):
            part = line[offset:offset + 3500]
            if text and len(text) + len(part) + 1 > 3500:
                await message.reply_text(text)
                text = ""
            text = f"{text}\n{part}" if text else part
    if text:
        await message.reply_text(text)


async def plan_command(update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_private_chat(update):
        return
    items = await asyncio.to_thread(weekly_plan, update.effective_user.id)
    lines = ["План на неделю"]
    for index, day in enumerate(WEEKDAYS):
        lines.extend(["", day])
        day_items = [item for item in items if item["weekday"] == index]
        lines.extend([plan_line(item) for item in day_items] or ["Нет упражнений."])
    await reply_lines(update.effective_message, lines)


async def today_command(update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_private_chat(update):
        return
    day = date.today().weekday()
    items = await asyncio.to_thread(weekly_plan, update.effective_user.id)
    today_items = [item for item in items if item["weekday"] == day]
    await reply_lines(update.effective_message, [f"Сегодня, {WEEKDAYS[day].lower()}",
                      *([plan_line(item) for item in today_items] or ["На сегодня упражнений в плане нет."])])


async def last_command(update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_private_chat(update):
        return
    workout = await asyncio.to_thread(last_workout, update.effective_user.id)
    if not workout:
        await update.effective_message.reply_text("Пока нет записанных тренировок.")
        return
    lines = [f'Последняя тренировка · {workout["date"]} {workout["time"] or ""}'.strip()]
    for exercise in workout["exercises"]:
        lines.extend(["", exercise["name"]])
        lines.extend(f'{index}. {s["reps"]} повторов × {format_weight(s["weight"])} кг'
                     for index, s in enumerate(exercise["sets"], 1))
    await reply_lines(update.effective_message, lines)


async def stats_command(update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_private_chat(update):
        return
    stats = await asyncio.to_thread(all_time_stats, update.effective_user.id)
    tonnes = f'{stats["volume"] / 1000:.3f}'.rstrip("0").rstrip(".").replace(".", ",") or "0"
    await update.effective_message.reply_text(
        f'Статистика за всё время\n'
        f'Дней с тренировками: {stats["days"]}\n'
        f'Записей тренировок: {stats["workouts"]}\n'
        f'Подходов: {stats["sets"]}\n'
        f'Повторов: {stats["reps"]}\n'
        f'Поднято: {tonnes} т'
    )


def main():
    if not BOT_TOKEN:
        raise SystemExit("Укажите BOT_TOKEN в .env")
    application = Application.builder().token(BOT_TOKEN).post_init(start_rest_worker).post_stop(stop_rest_worker).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("history", history))
    application.add_handler(CommandHandler("progress", progress))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("plan", plan_command))
    application.add_handler(CommandHandler("today", today_command))
    application.add_handler(CommandHandler("last", last_command))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(CallbackQueryHandler(export_progress, pattern=r"^progress:(7|30)$"))
    application.run_polling()


if __name__ == "__main__":
    main()
