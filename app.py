import hashlib
import hmac
import json
import math
import os
import sqlite3
import threading
import time
import uuid
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import parse_qsl

from dotenv import load_dotenv
from flask import Flask, g, jsonify, render_template, request

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
DATABASE = Path(os.getenv("DATABASE_PATH", BASE_DIR / "gymtracker.db"))
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
MAX_INIT_DATA_AGE = int(os.getenv("MAX_INIT_DATA_AGE", "86400"))
app = Flask(__name__)
_database_initialized = False
_database_init_lock = threading.Lock()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None

DB_INTEGRITY_ERRORS = (sqlite3.IntegrityError,) + ((psycopg.IntegrityError,) if psycopg else ())


class PostgresConnection:
    """Small adapter that lets the existing parameterized SQL work with PostgreSQL."""

    def __init__(self, url):
        if psycopg is None:
            raise RuntimeError("Install psycopg to use DATABASE_URL")
        self.connection = psycopg.connect(
            url,
            row_factory=dict_row,
            prepare_threshold=None,
            sslmode="require",
        )

    def execute(self, statement, params=()):
        ignore_duplicates = statement.lstrip().upper().startswith("INSERT OR IGNORE INTO")
        statement = statement.replace("INSERT OR IGNORE INTO", "INSERT INTO", 1)
        statement = statement.replace("?", "%s")
        if ignore_duplicates:
            statement = statement.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
        return self.connection.execute(statement, params)

    def executemany(self, statement, params):
        return self.connection.cursor().executemany(statement.replace("?", "%s"), params)

    def executescript(self, script):
        script = script.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()

from exercise_catalog import EXERCISE_CATEGORIES, EXERCISE_IMAGE_SLUGS

EXERCISE_IMAGE_FILES = json.loads((BASE_DIR / "exercise_images.json").read_text(encoding="utf-8"))


def exercise_image_url(name):
    files = EXERCISE_IMAGE_FILES.get(EXERCISE_IMAGE_SLUGS.get(name), {})
    return {"start": files.get("start") or files.get("main"), "peak": files.get("peak"),
            "preview": files.get("preview")}


def public_exercise(name, muscles, custom=False):
    return {
        "name": name,
        "muscles": muscles,
        "custom": custom,
        "images": {"start": None, "peak": None} if custom else exercise_image_url(name),
    }


def get_db():
    if "db" not in g:
        if DATABASE_URL:
            g.db = PostgresConnection(DATABASE_URL)
        else:
            DATABASE.parent.mkdir(parents=True, exist_ok=True)
            g.db = sqlite3.connect(DATABASE)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS workouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            workout_date TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS workouts_user_date ON workouts(user_id, workout_date DESC);
        CREATE TABLE IF NOT EXISTS exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            workout_id INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            position INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exercise_id INTEGER NOT NULL REFERENCES exercises(id) ON DELETE CASCADE,
            reps INTEGER NOT NULL,
            weight REAL NOT NULL,
            position INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS custom_exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            category TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, category, name)
        );
        CREATE INDEX IF NOT EXISTS custom_exercises_user_category
            ON custom_exercises(user_id, category);
        CREATE TABLE IF NOT EXISTS planned_exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6),
            category TEXT NOT NULL,
            name TEXT NOT NULL,
            position INTEGER NOT NULL DEFAULT 0,
            UNIQUE(user_id, weekday, category, name)
        );
        CREATE INDEX IF NOT EXISTS planned_exercises_user_day
            ON planned_exercises(user_id, weekday, position);
        CREATE TABLE IF NOT EXISTS rest_jobs (
            user_id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            deadline_ms BIGINT NOT NULL,
            next_attempt_ms BIGINT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reminder_preferences (
            user_id TEXT PRIMARY KEY,
            timezone TEXT NOT NULL DEFAULT 'UTC',
            enabled INTEGER NOT NULL DEFAULT 1,
            period TEXT NOT NULL DEFAULT 'morning'
        );
        CREATE TABLE IF NOT EXISTS reminder_deliveries (
            user_id TEXT NOT NULL,
            local_date TEXT NOT NULL,
            next_attempt_ms BIGINT NOT NULL DEFAULT 0,
            sent INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, local_date)
        );
        CREATE TABLE IF NOT EXISTS weekly_report_deliveries (
            user_id TEXT NOT NULL,
            week_start TEXT NOT NULL,
            next_attempt_ms BIGINT NOT NULL DEFAULT 0,
            sent INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, week_start)
        );
        CREATE TABLE IF NOT EXISTS profiles (
            user_id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            gender TEXT NOT NULL DEFAULT '',
            age INTEGER,
            activity_level INTEGER,
            weight_kg REAL,
            height_cm REAL,
            target_weight_kg REAL,
            goal TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
    """)
    # Add fields used by the exercise detail logger to existing databases.
    for table, column, definition in (
        ("workouts", "workout_time", "TEXT NOT NULL DEFAULT ''"),
        ("exercises", "notes", "TEXT NOT NULL DEFAULT ''"),
        ("exercises", "is_superset", "INTEGER NOT NULL DEFAULT 0"),
        ("planned_exercises", "plan_sets", "TEXT NOT NULL DEFAULT '[]'"),
        ("planned_exercises", "notes", "TEXT NOT NULL DEFAULT ''"),
        ("planned_exercises", "is_superset", "INTEGER NOT NULL DEFAULT 0"),
        ("reminder_preferences", "weekly_enabled", "INTEGER NOT NULL DEFAULT 1"),
    ):
        if DATABASE_URL:
            db.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {definition}")
        else:
            existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    existing_profiles = (
        {row["name"] for row in db.execute("PRAGMA table_info(profiles)")}
        if not DATABASE_URL else set()
    )
    for column, definition in (
        ("name", "TEXT NOT NULL DEFAULT ''"),
        ("gender", "TEXT NOT NULL DEFAULT ''"),
        ("age", "INTEGER"),
        ("activity_level", "INTEGER"),
        ("target_weight_kg", "REAL"),
        ("rest_enabled", "INTEGER NOT NULL DEFAULT 1"),
        ("rest_seconds", "INTEGER NOT NULL DEFAULT 90"),
    ):
        if DATABASE_URL:
            db.execute(f"ALTER TABLE profiles ADD COLUMN IF NOT EXISTS {column} {definition}")
        elif column not in existing_profiles:
            db.execute(f"ALTER TABLE profiles ADD COLUMN {column} {definition}")
    db.commit()


@app.before_request
def ensure_database():
    global _database_initialized
    if not _database_initialized:
        with _database_init_lock:
            if not _database_initialized:
                init_db()
                _database_initialized = True


def insert_and_get_id(db, statement, params):
    if DATABASE_URL:
        row = db.execute(statement.rstrip().rstrip(";") + " RETURNING id", params).fetchone()
        return row["id"]
    return db.execute(statement, params).lastrowid


def authenticated_user():
    """Validate Telegram's raw initData using the Bot API HMAC scheme."""
    if not BOT_TOKEN:
        app.logger.error("Telegram auth rejected: server_bot_token_missing")
        return None, ("Server authentication is not configured", 503)
    raw = request.headers.get("X-Telegram-Init-Data", "")
    if not raw or len(raw) > 16_384:
        app.logger.warning("Telegram auth rejected: init_data_missing_or_too_large")
        return None, ("Открой GymTracker кнопкой внутри Telegram.", 401)
    try:
        pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True)
        data = dict(pairs)
        if len(data) != len(pairs) or "hash" not in data:
            app.logger.warning("Telegram auth rejected: malformed_init_data")
            return None, ("Telegram прислал некорректные данные. Закрой Mini App и открой её заново из бота.", 401)
        received_hash = data.pop("hash")
        # Keep `signature` here: Telegram's HMAC check string excludes only `hash`.
        check_string = "\n".join(f"{key}={value}" for key, value in sorted(data.items()))
        secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest() 
        expected_hash = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_hash, received_hash):
            app.logger.warning("Telegram auth rejected: hmac_hash_mismatch")
            return None, ("Подпись данных Telegram не совпала. Проверь, что на Render развернута последняя версия app.py и указан токен этого бота.", 401)
        auth_date = int(data["auth_date"])
        now = int(time.time())
        if auth_date > now + 60:
            app.logger.warning("Telegram auth rejected: auth_date_in_future")
            return None, ("Время авторизации Telegram некорректно. Перезапусти Mini App.", 401)
        if now - auth_date > MAX_INIT_DATA_AGE:
            app.logger.warning("Telegram auth rejected: auth_data_expired")
            return None, ("Данные авторизации устарели. Закрой Mini App и снова открой её через бота.", 401)
        user = json.loads(data["user"])
        user_id = user.get("id")
        if not isinstance(user_id, (int, str)) or not str(user_id).isdigit():
            app.logger.warning("Telegram auth rejected: invalid_user_field")
            return None, ("Telegram не передал данные пользователя. Открой Mini App через бота.", 401)
        g.telegram_user = user
        return str(user_id), None
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        app.logger.warning("Telegram auth rejected: malformed_or_incomplete_init_data")
        return None, ("Invalid or expired Telegram authentication", 401)


@app.get("/")
def index():
    catalog = [
        {
            "id": category["id"],
            "name": category["name"],
            "exercises": [
                public_exercise(name, muscles)
                for name, muscles in category["exercises"]
            ],
        }
        for category in EXERCISE_CATEGORIES
    ]
    return render_template("index.html", exercise_catalog=catalog)


@app.get("/api/exercises")
def list_exercises():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    custom_rows = get_db().execute(
        "SELECT category, name FROM custom_exercises WHERE user_id = ? ORDER BY LOWER(name), name",
        (user_id,),
    ).fetchall()
    custom_by_category = {}
    for row in custom_rows:
        custom_by_category.setdefault(row["category"], []).append(row["name"])
    categories = []
    for category in EXERCISE_CATEGORIES:
        items = [
            public_exercise(name, muscles)
            for name, muscles in category["exercises"]
        ]
        items.extend(
            public_exercise(name, [], custom=True)
            for name in custom_by_category.get(category["id"], [])
        )
        categories.append({"id": category["id"], "name": category["name"], "exercises": items})
    return jsonify(categories=categories)


@app.post("/api/exercises")
def create_custom_exercise():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    payload = request.get_json(silent=True) or {}
    category = str(payload.get("category", ""))
    name = str(payload.get("name", "")).strip()
    allowed_categories = {item["id"] for item in EXERCISE_CATEGORIES}
    if category not in allowed_categories or not name or len(name) > 100:
        return jsonify(error="Укажите категорию и название до 100 символов."), 400
    category_data = next(item for item in EXERCISE_CATEGORIES if item["id"] == category)
    if any(name.casefold() == builtin_name.casefold() for builtin_name, _ in category_data["exercises"]):
        return jsonify(error="Это упражнение уже есть в базовом списке."), 409
    try:
        get_db().execute(
            "INSERT INTO custom_exercises(user_id, category, name) VALUES (?, ?, ?)",
            (user_id, category, name),
        )
        get_db().commit()
    except DB_INTEGRITY_ERRORS:
        return jsonify(error="Такое личное упражнение уже добавлено."), 409
    return jsonify(name=name, category=category, custom=True), 201


def exercise_exists_for_user(user_id, category_id, name):
    category = next((item for item in EXERCISE_CATEGORIES if item["id"] == category_id), None)
    if not category:
        return False
    if any(name == builtin_name for builtin_name, _ in category["exercises"]):
        return True
    return get_db().execute(
        "SELECT 1 FROM custom_exercises WHERE user_id = ? AND category = ? AND name = ?",
        (user_id, category_id, name),
    ).fetchone() is not None


@app.get("/api/plan")
def list_weekly_plan():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    rows = get_db().execute(
        "SELECT id, weekday, category, name, plan_sets, notes, is_superset FROM planned_exercises WHERE user_id = ? ORDER BY weekday, position, id",
        (user_id,),
    ).fetchall()
    plan = []
    for row in rows:
        item = dict(row)
        item["sets"] = json.loads(item.pop("plan_sets"))
        plan.append(item)
    return jsonify(plan=plan)


@app.post("/api/plan")
def add_weekly_plan_exercise():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    payload = request.get_json(silent=True) or {}
    try:
        weekday = int(payload.get("weekday"))
    except (TypeError, ValueError):
        return jsonify(error="Выбери день недели."), 400
    category = str(payload.get("category", ""))
    name = str(payload.get("name", "")).strip()
    if weekday not in range(7) or len(name) > 100 or not name or not exercise_exists_for_user(user_id, category, name):
        return jsonify(error="Выбери упражнение из каталога."), 400
    sets = payload.get("sets", [])
    notes = str(payload.get("notes", ""))[:1000]
    if not isinstance(sets, list) or len(sets) > 100:
        return jsonify(error="Проверь подходы."), 400
    try:
        normalized = [{"reps": int(item["reps"]), "weight": float(item["weight"])} for item in sets]
        if any(not 1 <= item["reps"] <= 1000 or not math.isfinite(item["weight"])
               or not 0 <= item["weight"] <= 10000 for item in normalized):
            raise ValueError
    except (TypeError, ValueError, KeyError, OverflowError):
        return jsonify(error="Проверь подходы."), 400
    try:
        plan_id = insert_and_get_id(get_db(),
            "INSERT INTO planned_exercises(user_id, weekday, category, name, plan_sets, notes, is_superset) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, weekday, category, name, json.dumps(normalized), notes, int(bool(payload.get("is_superset")))),
        )
        get_db().commit()
    except DB_INTEGRITY_ERRORS:
        return jsonify(error="Это упражнение уже добавлено на этот день."), 409
    return jsonify(id=plan_id, weekday=weekday, category=category, name=name), 201


@app.delete("/api/plan/<int:plan_id>")
def remove_weekly_plan_exercise(plan_id):
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    cursor = get_db().execute(
        "DELETE FROM planned_exercises WHERE id = ? AND user_id = ?",
        (plan_id, user_id),
    )
    get_db().commit()
    if not cursor.rowcount:
        return jsonify(error="Упражнение не найдено."), 404
    return jsonify(ok=True)


@app.route("/api/reminders", methods=["GET", "PUT"])
def reminder_preferences():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    db = get_db()
    db.execute("INSERT OR IGNORE INTO reminder_preferences(user_id) VALUES (?)", (user_id,))
    if request.method == "PUT":
        payload = request.get_json(silent=True) or {}
        if "timezone" in payload:
            timezone = str(payload["timezone"])
            try:
                ZoneInfo(timezone)
            except (ZoneInfoNotFoundError, ValueError):
                return jsonify(error="Не удалось определить часовой пояс."), 400
            db.execute("UPDATE reminder_preferences SET timezone = ? WHERE user_id = ?", (timezone, user_id))
        if "period" in payload:
            if payload["period"] not in ("morning", "evening"):
                return jsonify(error="Выбери утро или вечер."), 400
            db.execute("UPDATE reminder_preferences SET period = ? WHERE user_id = ?", (payload["period"], user_id))
        if "enabled" in payload:
            if not isinstance(payload["enabled"], bool):
                return jsonify(error="Проверь настройку напоминаний."), 400
            db.execute("UPDATE reminder_preferences SET enabled = ? WHERE user_id = ?",
                       (int(payload["enabled"]), user_id))
        if "weekly_enabled" in payload:
            if not isinstance(payload["weekly_enabled"], bool):
                return jsonify(error="Проверь настройку недельного отчёта."), 400
            db.execute("UPDATE reminder_preferences SET weekly_enabled = ? WHERE user_id = ?",
                       (int(payload["weekly_enabled"]), user_id))
    db.commit()
    row = db.execute("SELECT timezone, enabled, period, weekly_enabled FROM reminder_preferences WHERE user_id = ?",
                     (user_id,)).fetchone()
    return jsonify(timezone=row["timezone"], enabled=bool(row["enabled"]), period=row["period"],
                   weekly_enabled=bool(row["weekly_enabled"]))


@app.get("/api/profile")
def get_profile():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    db = get_db()
    telegram_user = getattr(g, "telegram_user", {})
    db.execute("INSERT OR IGNORE INTO profiles(user_id, name) VALUES (?, ?)",
               (user_id, str(telegram_user.get("first_name", ""))[:80]))
    db.commit()
    row = db.execute(
        "SELECT name, gender, age, activity_level, weight_kg, height_cm, target_weight_kg, goal, rest_enabled, rest_seconds FROM profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    return jsonify({
        "first_name": telegram_user.get("first_name", ""),
        "last_name": telegram_user.get("last_name", ""),
        "username": telegram_user.get("username", ""),
        "name": row["name"],
        "gender": row["gender"],
        "age": row["age"],
        "activity_level": row["activity_level"],
        "weight_kg": row["weight_kg"] if row else None,
        "height_cm": row["height_cm"] if row else None,
        "target_weight_kg": row["target_weight_kg"] if row else None,
        "goal": row["goal"] if row else "",
        "rest_enabled": bool(row["rest_enabled"]),
        "rest_seconds": row["rest_seconds"],
    })


@app.put("/api/profile")
def update_profile():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    payload = request.get_json(silent=True) or {}
    try:
        name = str(payload.get("name", "")).strip()
        gender = str(payload.get("gender", "")).strip()
        age = int(payload.get("age")) if payload.get("age") not in (None, "") else None
        activity_level = int(payload.get("activity_level")) if payload.get("activity_level") not in (None, "") else None
        weight = float(payload["weight_kg"]) if payload.get("weight_kg") not in (None, "") else None
        height = float(payload["height_cm"]) if payload.get("height_cm") not in (None, "") else None
        target_weight = float(payload["target_weight_kg"]) if payload.get("target_weight_kg") not in (None, "") else None
        goal = str(payload.get("goal", "")).strip()[:200]
        rest_enabled = int(bool(payload.get("rest_enabled", True)))
        rest_seconds = int(payload.get("rest_seconds", 90))
        if not 15 <= rest_seconds <= 900:
            return jsonify(error="Время отдыха должно быть от 15 до 900 секунд."), 400
        if not name or len(name) > 80 or gender not in ("male", "female"):
            return jsonify(error="Укажи имя и выбери пол."), 400
        if age is None or not 13 <= age <= 100:
            return jsonify(error="Укажи возраст от 13 до 100 лет."), 400
        if activity_level not in (1, 2, 3):
            return jsonify(error="Выбери уровень активности."), 400
        if weight is None or not math.isfinite(weight) or not 20 <= weight <= 500:
            raise ValueError
        if height is None or not math.isfinite(height) or not 80 <= height <= 250:
            raise ValueError
        if target_weight is not None and (not math.isfinite(target_weight) or not 20 <= target_weight <= 500):
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        return jsonify(error="Проверь вес и рост."), 400
    get_db().execute("""
        INSERT INTO profiles(user_id, name, gender, age, activity_level, weight_kg, height_cm, target_weight_kg, goal, rest_enabled, rest_seconds, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            name = excluded.name,
            gender = excluded.gender,
            age = excluded.age,
            activity_level = excluded.activity_level,
            weight_kg = excluded.weight_kg,
            height_cm = excluded.height_cm,
            target_weight_kg = excluded.target_weight_kg,
            goal = excluded.goal,
            rest_enabled = excluded.rest_enabled,
            rest_seconds = excluded.rest_seconds,
            updated_at = CURRENT_TIMESTAMP
    """, (user_id, name, gender, age, activity_level, weight, height, target_weight, goal, rest_enabled, rest_seconds))
    get_db().commit()
    return jsonify(ok=True)


@app.post("/api/nutrition")
def calculate_nutrition():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    row = get_db().execute(
        "SELECT gender, age, activity_level, weight_kg, height_cm, target_weight_kg FROM profiles WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if not row or row["age"] is None or row["weight_kg"] is None or row["height_cm"] is None or row["activity_level"] not in (1, 2, 3):
        return jsonify(error="Заполни профиль и выбери уровень активности."), 400
    activity = row["activity_level"]
    weight, height = row["weight_kg"], row["height_cm"]
    age = row["age"]
    if age < 19:
        return jsonify(guidance_only=True, message="В период роста потребности в питании индивидуальны. Обсуди питание с педиатром или диетологом вместе с родителем или другим взрослым, которому доверяешь.")
    factors = {1: 1.4, 2: 1.6, 3: 1.8}
    bmr = 10 * weight + 6.25 * height - 5 * age + (5 if row["gender"] == "male" else -161)
    calories = bmr * factors[activity]
    target = row["target_weight_kg"]
    goal = "поддержание"
    if target is not None and target < weight:
        goal = "снижение веса"
        if age >= 19:
            calories *= 0.85
    elif target is not None and target > weight:
        goal = "набор веса"
        if age >= 19:
            calories *= 1.10
    protein = round(weight * 1.8)
    fat = round(weight * 0.8)
    carbs = max(0, round((calories - protein * 4 - fat * 9) / 4))
    macro_calories = {"protein": protein * 4, "fat": fat * 9, "carbs": carbs * 4}
    total_macro_calories = sum(macro_calories.values()) or 1
    return jsonify(
        calories=round(calories), protein_g=protein, fat_g=fat, carbs_g=carbs, goal=goal,
        activity_level=activity,
        protein_pct=round(macro_calories["protein"] / total_macro_calories * 100),
        fat_pct=round(macro_calories["fat"] / total_macro_calories * 100),
        carbs_pct=round(macro_calories["carbs"] / total_macro_calories * 100),
    )


@app.get("/api/workouts")
def list_workouts():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    rows = get_db().execute("""
        SELECT id, workout_date, workout_time FROM workouts WHERE user_id = ?
        ORDER BY workout_date DESC, id DESC
    """, (user_id,)).fetchall()
    workouts = []
    for row in rows:
        exercises = get_db().execute(
            "SELECT id, name, notes, is_superset FROM exercises WHERE workout_id = ? ORDER BY position", (row["id"],)
        ).fetchall()
        items = []
        for exercise in exercises:
            sets = get_db().execute(
                "SELECT reps, weight FROM sets WHERE exercise_id = ? ORDER BY position", (exercise["id"],)
            ).fetchall()
            items.append({"name": exercise["name"], "notes": exercise["notes"], "is_superset": bool(exercise["is_superset"]), "sets": [dict(s) for s in sets]})
        workouts.append({"id": row["id"], "date": row["workout_date"], "time": row["workout_time"], "exercises": items})
    return jsonify(workouts)


@app.get("/api/workouts/previous")
def previous_workout_sets():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    name = request.args.get("name", "").strip()
    before = request.args.get("before", "")
    try:
        date.fromisoformat(before)
    except ValueError:
        return jsonify(error="Укажите корректную дату."), 400
    if not name or len(name) > 100:
        return jsonify(sets=[])
    db = get_db()
    exercise = db.execute("""
        SELECT e.id FROM exercises e JOIN workouts w ON w.id = e.workout_id
        WHERE w.user_id = ? AND e.name = ? AND w.workout_date < ?
        ORDER BY w.workout_date DESC, w.id DESC, e.position DESC LIMIT 1
    """, (user_id, name, before)).fetchone()
    if not exercise:
        return jsonify(sets=[])
    sets = db.execute(
        "SELECT reps, weight FROM sets WHERE exercise_id = ? ORDER BY position",
        (exercise["id"],),
    ).fetchall()
    return jsonify(sets=[dict(item) for item in sets])


@app.delete("/api/workouts/<int:workout_id>")
def delete_workout(workout_id):
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    db = get_db()
    deleted = db.execute(
        "DELETE FROM workouts WHERE id = ? AND user_id = ?", (workout_id, user_id)
    ).rowcount
    db.commit()
    if not deleted:
        return jsonify(error="Тренировка не найдена."), 404
    return jsonify(ok=True)


@app.route("/api/rest-timer", methods=["GET", "PUT", "DELETE"])
def rest_timer():
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    db = get_db()
    if request.method == "GET":
        row = db.execute("SELECT deadline_ms FROM rest_jobs WHERE user_id = ?", (user_id,)).fetchone()
        return jsonify(deadline_ms=row["deadline_ms"] if row else 0)
    if request.method == "DELETE":
        db.execute("DELETE FROM rest_jobs WHERE user_id = ?", (user_id,))
        db.commit()
        return jsonify(deadline_ms=0)
    payload = request.get_json(silent=True) or {}
    try:
        seconds = int(payload.get("seconds", 90))
        if not 1 <= seconds <= 900:
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        return jsonify(error="Некорректное время таймера."), 400
    deadline = int(time.time() * 1000) + seconds * 1000
    db.execute("""
        INSERT INTO rest_jobs(user_id, job_id, deadline_ms, next_attempt_ms) VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET job_id = excluded.job_id,
            deadline_ms = excluded.deadline_ms, next_attempt_ms = excluded.next_attempt_ms
    """, (user_id, str(uuid.uuid4()), deadline, deadline))
    db.commit()
    return jsonify(deadline_ms=deadline)


def workout_achievements(db, user_id, exercises):
    """Compare each exercise with its best previously saved workout."""
    combined = {}
    for name, sets, _notes, _superset in exercises:
        combined.setdefault(name, []).extend(sets)
    results = []
    for name, sets in combined.items():
        previous = db.execute(
            """SELECT w.id, MAX(s.weight) AS weight, SUM(s.weight * s.reps) AS volume
               FROM workouts w JOIN exercises e ON e.workout_id = w.id
               JOIN sets s ON s.exercise_id = e.id
               WHERE w.user_id = ? AND e.name = ? GROUP BY w.id""",
            (user_id, name),
        ).fetchall()
        weight = max((item["weight"] for item in previous), default=0)
        volume = sum(reps * kg for reps, kg in sets)
        old_volume = max((item["volume"] for item in previous), default=0)
        current_weight = max(kg for _reps, kg in sets)
        records = []
        if previous:
            for metric, old, new in (("weight", weight, current_weight), ("volume", old_volume, volume)):
                if new > old and not math.isclose(new, old, rel_tol=1e-9, abs_tol=1e-9):
                    records.append({"metric": metric, "previous": old, "current": new})
        results.append({"name": name, "kind": "first" if not previous else "record" if records else "saved",
                        "sets": len(sets), "reps": sum(reps for reps, _kg in sets),
                        "weight": current_weight, "volume": volume, "records": records})
    return results


@app.post("/api/workouts")
@app.put("/api/workouts/<int:workout_id>")
def create_workout(workout_id=None):
    user_id, error = authenticated_user()
    if error:
        return jsonify(error=error[0]), error[1]
    payload = request.get_json(silent=True) or {}
    workout_date = payload.get("date")
    workout_time = str(payload.get("time", "")).strip()
    exercises = payload.get("exercises")
    try:
        date.fromisoformat(workout_date)
    except (TypeError, ValueError):
        return jsonify(error="Укажите корректную дату."), 400
    if not isinstance(exercises, list) or not exercises:
        return jsonify(error="Добавьте хотя бы одно упражнение."), 400
    if len(exercises) > 30:
        return jsonify(error="Слишком много упражнений."), 400
    normalized = []
    try:
        if workout_time and (len(workout_time) != 5 or workout_time[2] != ":"):
            raise ValueError
        for exercise in exercises:
            name = str(exercise.get("name", "")).strip()
            notes = str(exercise.get("notes", "")).strip()[:1000]
            is_superset = bool(exercise.get("is_superset", False))
            sets = exercise.get("sets")
            if not name or len(name) > 100 or not isinstance(sets, list) or not sets or len(sets) > 50:
                raise ValueError
            clean_sets = []
            for item in sets:
                reps, weight = int(item["reps"]), float(item["weight"])
                if reps < 1 or reps > 1000 or not math.isfinite(weight) or weight < 0 or weight > 10000:
                    raise ValueError
                clean_sets.append((reps, weight))
            normalized.append((name, clean_sets, notes, is_superset))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return jsonify(error="Проверьте упражнения, повторы и вес."), 400

    db = get_db()
    achievements = workout_achievements(db, user_id, normalized) if workout_id is None else []
    if workout_id is None:
        workout_id = insert_and_get_id(
            db,
            "INSERT INTO workouts(user_id, workout_date, workout_time) VALUES (?, ?, ?)",
            (user_id, workout_date, workout_time),
        )
        status = 201
    else:
        existing = db.execute(
            "SELECT id FROM workouts WHERE id = ? AND user_id = ?", (workout_id, user_id)
        ).fetchone()
        if not existing:
            return jsonify(error="Тренировка не найдена."), 404
        db.execute(
            "UPDATE workouts SET workout_date = ?, workout_time = ? WHERE id = ? AND user_id = ?",
            (workout_date, workout_time, workout_id, user_id),
        )
        db.execute("DELETE FROM exercises WHERE workout_id = ?", (workout_id,))
        status = 200
    for exercise_index, (name, sets, notes, is_superset) in enumerate(normalized):
        exercise_id = insert_and_get_id(db,
            "INSERT INTO exercises(workout_id, name, position, notes, is_superset) VALUES (?, ?, ?, ?, ?)",
            (workout_id, name, exercise_index, notes, int(is_superset)),
        )
        db.executemany(
            "INSERT INTO sets(exercise_id, reps, weight, position) VALUES (?, ?, ?, ?)",
            [(exercise_id, reps, weight, index) for index, (reps, weight) in enumerate(sets)],
        )
    db.commit()
    return jsonify(id=workout_id, achievements=achievements), status


if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")), debug=False)
