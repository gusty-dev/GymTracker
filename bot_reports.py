"""Workout summaries and CSV exports for the Telegram bot."""
import csv
import io
import json
from datetime import date, timedelta


def period_bounds(days, today=None):
    today = today or date.today()
    return (today - timedelta(days=days - 1)).isoformat(), today.isoformat()


def visit_count(user_id, days=7, today=None):
    from app import app, get_db

    first, last = period_bounds(days, today)
    with app.app_context():
        row = get_db().execute(
            "SELECT COUNT(DISTINCT workout_date) AS total FROM workouts "
            "WHERE user_id = ? AND workout_date >= ? AND workout_date <= ?",
            (str(user_id), first, last),
        ).fetchone()
        return row["total"], first, last


def workout_csv(user_id, days, today=None):
    from app import app, get_db

    first, last = period_bounds(days, today)
    with app.app_context():
        rows = get_db().execute(
            """SELECT w.workout_date, w.workout_time, e.name, e.notes, e.is_superset,
                      s.position, s.reps, s.weight
               FROM workouts w
               JOIN exercises e ON e.workout_id = w.id
               JOIN sets s ON s.exercise_id = e.id
               WHERE w.user_id = ? AND w.workout_date >= ? AND w.workout_date <= ?
               ORDER BY w.workout_date, w.id, e.position, s.position""",
            (str(user_id), first, last),
        ).fetchall()
    if not rows:
        return None
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Дата", "Время", "Упражнение", "Подход", "Повторы", "Вес (кг)", "Заметки", "Суперсет"])
    for row in rows:
        writer.writerow([row["workout_date"], row["workout_time"], row["name"],
                         row["position"] + 1, row["reps"], row["weight"],
                         row["notes"], "Да" if row["is_superset"] else "Нет"])
    return io.BytesIO(output.getvalue().encode("utf-8-sig"))


def weekly_plan(user_id):
    from app import app, get_db

    with app.app_context():
        rows = get_db().execute(
            "SELECT weekday, name, plan_sets FROM planned_exercises "
            "WHERE user_id = ? ORDER BY weekday, position, id", (str(user_id),)
        ).fetchall()
    return [{"weekday": row["weekday"], "name": row["name"],
             "sets": json.loads(row["plan_sets"])} for row in rows]


def last_workout(user_id):
    from app import app, get_db

    with app.app_context():
        db = get_db()
        workout = db.execute(
            "SELECT id, workout_date, workout_time FROM workouts WHERE user_id = ? "
            "ORDER BY workout_date DESC, workout_time DESC, id DESC LIMIT 1", (str(user_id),)
        ).fetchone()
        if not workout:
            return None
        exercises = db.execute(
            "SELECT id, name FROM exercises WHERE workout_id = ? ORDER BY position",
            (workout["id"],),
        ).fetchall()
        items = []
        for exercise in exercises:
            sets = db.execute(
                "SELECT reps, weight FROM sets WHERE exercise_id = ? ORDER BY position",
                (exercise["id"],),
            ).fetchall()
            items.append({"name": exercise["name"], "sets": [dict(item) for item in sets]})
    return {"date": workout["workout_date"], "time": workout["workout_time"], "exercises": items}


def all_time_stats(user_id):
    from app import app, get_db

    with app.app_context():
        row = get_db().execute(
            """SELECT COUNT(DISTINCT w.id) AS workouts, COUNT(DISTINCT w.workout_date) AS days,
                      COUNT(s.id) AS sets, COALESCE(SUM(s.reps), 0) AS reps,
                      COALESCE(SUM(s.reps * s.weight), 0) AS volume
               FROM workouts w
               LEFT JOIN exercises e ON e.workout_id = w.id
               LEFT JOIN sets s ON s.exercise_id = e.id
               WHERE w.user_id = ?""", (str(user_id),)
        ).fetchone()
    return dict(row)
