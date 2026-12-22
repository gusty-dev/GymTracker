"""Curated Russian exercise names and matching RepDB illustration IDs."""

# Keep existing category IDs and exercise names for saved plans and history.
CATALOG = [
    ("biceps", "Бицепс", ["biceps"], [
        ("Сгибание рук со штангой", "barbell-curl"),
        ("Сгибание гантелей молотком", "hammer-curl"),
        ("Сгибание гантелей сидя", "seated-dumbbell-curl"),
        ("Сгибание рук на скамье Скотта", "preacher-curl"),
        ("Концентрированное сгибание", "concentration-curl"),
        ("Сгибание рук на нижнем блоке", "cable-curl"),
    ]),
    ("chest", "Грудь", ["chest", "triceps", "shoulders"], [
        ("Жим лёжа", "bench-press"),
        ("Жим гантелей лёжа", "db-bench-press"),
        ("Жим на наклонной скамье", "incline-bench-press"),
        ("Отжимания", "push-up"),
        ("Сведения в кроссовере", "cable-fly"),
        ("Разведения гантелей лёжа", "db-fly"),
        ("Жим в тренажёре", "chest-press-machine"),
        ("Отжимания с ногами на опоре", "decline-push-up"),
    ]),
    ("back", "Спина", ["lats", "upperback", "biceps"], [
        ("Подтягивания", "pull-up"),
        ("Тяга верхнего блока", "lat-pulldown"),
        ("Тяга штанги в наклоне", "barbell-row"),
        ("Горизонтальная тяга блока", "seated-cable-row"),
        ("Становая тяга", "deadlift"),
        ("Тяга гантели одной рукой", "single-arm-db-row"),
        ("Тяга прямыми руками", "straight-arm-pulldown"),
        ("Гиперэкстензия с удержанием", "hyperextension-hold-bench"),
    ]),
    ("triceps", "Трицепс", ["triceps"], [
        ("Разгибание рук на блоке", "tricep-pushdown"),
        ("Французский жим", "lying-tricep-extension"),
        ("Разгибание гантели над головой", "overhead-tricep-extension"),
        ("Отжимания на брусьях", "dips"),
        ("Разгибание рук с V-рукоятью", "v-bar-tricep-pushdown"),
        ("Жим узким хватом", "close-grip-bench-press"),
    ]),
    ("shoulders", "Плечи", ["shoulders", "triceps"], [
        ("Жим над головой", "ohp"),
        ("Разведения гантелей в стороны", "lateral-raise"),
        ("Разведения гантелей в наклоне", "dumbbell-reverse-fly"),
        ("Тяга к подбородку", "upright-row"),
        ("Жим Арнольда", "arnold-press"),
        ("Разведения на нижнем блоке", "cable-lateral-raise"),
    ]),
    ("abs", "Пресс", ["abs"], [
        ("Планка", "plank"),
        ("Скручивания", "crunches"),
        ("Подъём ног", "lying-leg-raise"),
        ("Обратные скручивания", "reverse-crunches"),
        ("Скручивания на блоке", "cable-crunch"),
        ("Велосипед", "bicycle-crunch"),
        ("Ролик для пресса", "ab-wheel-rollout"),
    ]),
    ("legs", "Ноги", ["quads", "hamstrings", "glutes"], [
        ("Приседания со штангой", "squat"),
        ("Жим ногами", "leg-press"),
        ("Выпады", "db-lunge"),
        ("Румынская тяга", "romanian-deadlift"),
        ("Сгибание ног в тренажёре", "leg-curl"),
        ("Разгибание ног в тренажёре", "leg-extension"),
        ("Болгарские приседания", "bulgarian-split-squat"),
        ("Приседания без веса", "bodyweight-squat"),
        ("Ягодичный мостик", "hip-thrust"),
        ("Подъём на носки", "standing-calf-raise"),
    ]),
    ("traps", "Трапеция", ["traps", "upperback"], [
        ("Шраги", "shrug"),
        ("Шраги с гантелями", "db-shrug"),
        ("Шраги в машине Смита", "smith-machine-shrug"),
        ("Шраги с гантелями на наклонной скамье", "chest-supported-dumbbell-shrug"),
    ]),
    ("cardio", "Кардио", ["cardio"], [
        ("Бег", "running"),
        ("Беговая дорожка", "treadmill-running"),
        ("Велотренажёр", "cycling"),
        ("Гребной тренажёр", "rowing-machine"),
    ]),
    ("glutes", "Ягодицы", ["glutes", "hamstrings"], [
        ("Ягодичный мостик", "hip-thrust"),
        ("Ягодичный мостик без веса", "glute-bridge"),
        ("Ягодичный мостик на одной ноге", "single-leg-glute-bridge"),
        ("Ягодичный мостик с резинкой", "banded-glute-bridge"),
        ("Ягодичный мостик на одной ноге с опорой", "single-leg-hip-thrust"),
    ]),
    ("forearms", "Предплечья", ["forearms"], [
        ("Сгибание кистей со штангой", "barbell-wrist-curl"),
        ("Сгибание кистей с гантелями", "dumbbell-wrist-curl"),
        ("Разгибание кистей с гантелями", "db-reverse-wrist-curl"),
        ("Сгибание кистей на блоке", "cable-wrist-curl"),
    ]),
    ("calves", "Икры", ["calves"], [
        ("Подъём на носки", "standing-calf-raise"),
        ("Подъём на носки со штангой", "barbell-calf-raise"),
        ("Подъём на носки сидя", "seated-calf-raise"),
        ("Подъём на носок одной ногой", "single-leg-calf-raise"),
        ("Подъём на носки в тренажёре", "machine-calf-raise"),
    ]),
]

EXTRA_EXERCISES = {
    "biceps": [
        ("Сгибание гантелей стоя", "alternating-dumbbell-curl"),
        ("Сгибание гантелей на наклонной скамье", "incline-dumbbell-curl"),
        ("Сгибание рук обратным хватом", "reverse-curl"),
    ],
    "triceps": [
        ("Разгибание рук с верхнего блока из-за головы", "cable-overhead-triceps-extension"),
        ("Отжимания узким упором", "diamond-push-up"),
    ],
    "shoulders": [
        ("Жим гантелей сидя", "dumbbell-shoulder-press"),
        ("Подъём гантелей перед собой", "dumbbell-front-raise"),
    ],
    "abs": [("Мёртвый жук", "dead-bug")],
    "traps": [
        ("Шраги на блоке", "cable-shrug"),
        ("Тяга каната к лицу", "face-pulls"),
        ("Фермерская прогулка", "farmers-walk"),
        ("Тяга к подбородку на блоке", "cable-upright-row"),
    ],
    "cardio": [
        ("Скакалка", "jump-rope"),
        ("Эллиптический тренажёр", "elliptical"),
        ("Бёрпи", "burpees"),
        ("Прыжки с разведением рук и ног", "jumping-jacks"),
    ],
    "glutes": [
        ("Ягодичный мостик с гантелью", "dumbbell-hip-thrust"),
        ("Отведение ноги назад на блоке", "cable-glute-kickback"),
        ("Болгарские выпады", "bulgarian-split-squat"),
    ],
    "forearms": [
        ("Разгибание кистей со штангой", "reverse-wrist-curl"),
        ("Удержание блинов пальцами", "plate-pinch-hold"),
        ("Кистевой ролик", "wrist-roller"),
        ("Обратное сгибание рук", "reverse-curl"),
    ],
    "calves": [
        ("Подъём на носки в жиме ногами", "leg-press-calf-raise"),
        ("Подъём на носки в машине Смита", "smith-machine-calf-raise"),
        ("Подъём на носки с гантелями", "dumbbell-calf-raise"),
    ],
}
for key, _, _, exercises in CATALOG:
    exercises.extend(EXTRA_EXERCISES.get(key, []))

EXERCISE_CATEGORIES = [
    {"id": key, "name": title, "exercises": [(name, muscles) for name, _ in exercises]}
    for key, title, muscles, exercises in CATALOG
]
EXERCISE_IMAGE_SLUGS = {
    name: slug for _, _, _, exercises in CATALOG for name, slug in exercises
}
