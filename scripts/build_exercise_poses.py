"""Build local exercise illustrations from Open Exercise Illustrations (CC0).

Requires Pillow for asset preparation only. Run from the project root.
"""
import concurrent.futures
import io
import json
import sys
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from exercise_catalog import EXERCISE_IMAGE_SLUGS
BASE = "https://raw.githubusercontent.com/hitmanrepo/open-exercise-illustrations/main/"
CACHE = Path(tempfile.gettempdir()) / "gymtracker-pose-cache"
OUTPUT = ROOT / "static" / "exercise-poses"
ALIASES = {
    "hammer-curl": "hammer-curls", "db-bench-press": "dumbbell-chest-press",
    "cable-fly": "cable-crossover", "db-fly": "dumbbell-fly",
    "barbell-row": "bent-over-row", "single-arm-db-row": "dumbbell-row",
    "hyperextension-hold-bench": None,
    "tricep-pushdown": "tricep-pushdowns", "lying-tricep-extension": "skull-crushers",
    "overhead-tricep-extension": "overhead-triceps-extension",
    "v-bar-tricep-pushdown": "tricep-pushdowns",
    "ohp": "overhead-press", "lateral-raise": "lateral-raises",
    "dumbbell-reverse-fly": "rear-delt-fly", "lying-leg-raise": "leg-raises",
    "reverse-crunches": "reverse-crunch", "db-lunge": "dumbbell-lunge",
    "hip-thrust": "hip-thrusts", "standing-calf-raise": "standing-calf-raise-machine",
    "shrug": "shrugs", "db-shrug": "dumbbell-shrug",
    "chest-supported-dumbbell-shrug": None,
    "running": "treadmill-run", "treadmill-running": "treadmill-run",
    "cycling": "stationary-bike", "single-leg-hip-thrust": None,
    "barbell-wrist-curl": None, "cable-wrist-curl": None,
    "db-reverse-wrist-curl": "dumbbell-reverse-wrist-curl",
    "barbell-calf-raise": None, "machine-calf-raise": "standing-calf-raise-machine",
    "v-bar-tricep-pushdown": None, "dumbbell-front-raise": "front-raises",
    "cable-glute-kickback": "cable-kickback",
}


def fetch(path):
    return urllib.request.urlopen(BASE + path, timeout=40).read()


def prepare(data):
    image = Image.open(io.BytesIO(data)).convert("RGB")
    gray = ImageOps.grayscale(image)
    # Remove the dark studio background while retaining the figure and equipment.
    alpha = gray.point(lambda p: max(0, min(255, (p - 32) * 255 // 27)))
    box = alpha.getbbox()
    if box:
        pad = max(12, int(max(box[2] - box[0], box[3] - box[1]) * .04))
        box = (max(0, box[0] - pad), max(0, box[1] - pad),
               min(image.width, box[2] + pad), min(image.height, box[3] + pad))
        gray, alpha = gray.crop(box), alpha.crop(box)
    alpha = gray.point(lambda p: max(0, min(255, (p - 12) * 255 // 22)))
    image = Image.merge("RGBA", (gray, gray, gray, alpha))
    image.thumbnail((440, 440), Image.Resampling.LANCZOS)
    return image


def main():
    CACHE.mkdir(exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    metadata = json.loads(fetch("exercises.json"))
    exercises = {item["id"]: item for item in metadata["exercises"]}
    manifest_path = ROOT / "exercise_images.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf8"))
    tasks = []
    for slug in sorted(set(EXERCISE_IMAGE_SLUGS.values())):
        source = ALIASES.get(slug, slug)
        if source is None:
            continue  # Preserve the existing matching RepDB artwork.
        if source not in exercises:
            raise ValueError(f"Missing source for {slug}: {source}")
        tasks.append((slug, exercises[source]))

    def build(task):
        slug, item = task
        result = {}
        for pose, target in (("start", "start"), ("end", "peak"), ("hold", "start")):
            path = item["images"].get(pose)
            if not path:
                continue
            cached = CACHE / (item["id"] + "-" + pose + ".webp")
            if not cached.exists():
                cached.write_bytes(fetch(path))
            image = prepare(cached.read_bytes())
            filename = f"{slug}-{target}.webp"
            image.save(OUTPUT / filename, "WEBP", quality=88, method=4)
            result[target] = "/static/exercise-poses/" + filename
        return slug, result

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        for slug, files in pool.map(build, tasks):
            manifest[slug] = files
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"Prepared {len(tasks)} exercise illustrations.")


if __name__ == "__main__":
    # Make the project module available when running this file directly.
    main()
