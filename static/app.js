const tg = window.Telegram?.WebApp;
tg?.ready();
tg?.expand();

const statusEl = document.querySelector("#status");
const dialog = document.querySelector("#workout-dialog");
const exerciseList = document.querySelector("#exercises");
const initData = tg?.initData || "";
let exerciseCategories = JSON.parse(document.querySelector("#exercise-catalog").textContent);
let weeklyPlan = [];
let currentCategory = null;
let selectedExercise = null;
let planTargetDay = 0;
let selectedPlanDay = (new Date().getDay() + 6) % 7;
let planPickerActive = false;
let recordPlanMode = false;
let planEditMode = false;
let onboardingComplete = true;
let profileEditMode = false;
let savedProfile = null;
let profileSaving = false;
let profileLoading = null;
let reminderSettingsLoaded = false;
let editingWorkoutId = null;
let editingWorkoutTime = "";
let restDeadline = 0;
let historyWorkouts = [];
let historyDateFilter = null;
let visitMonth = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
let visitSelectedDate = null;
let resultItems = [];
let resultIndex = 0;
let resultFromCatalog = false;
let entryStartedAt = 0;

const weekdays = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"];
const targetLabels = { chest: "грудь", shoulders: "плечи", triceps: "трицепс", biceps: "бицепс", abs: "пресс", quads: "квадрицепсы", calves: "икры", upperback: "верх спины", lats: "широчайшие", glutes: "ягодицы", hamstrings: "бицепс бедра", traps: "трапеция", forearms: "предплечья", cardio: "выносливость" };
const categoryMuscles = { chest: ["chest"], back: ["lats", "upperback"], shoulders: ["shoulders"], biceps: ["biceps"], triceps: ["triceps"], legs: ["quads", "hamstrings", "glutes", "calves"], abs: ["abs"], traps: ["upperback"], cardio: [], glutes: ["glutes"], forearms: [], calves: ["calves"] };
function categoryArtwork(category) {
  const holder = document.createElement("span");
  holder.className = "category-anatomy";
  const image = document.createElement("img");
  image.src = `/static/category-images/${category.id}.png`;
  image.alt = "";
  image.loading = "lazy";
  image.onerror = () => holder.replaceChildren(makeMuscleFigure(musclesForCategory(category.id)));
  holder.append(image);
  return holder;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Telegram-Init-Data": initData, ...options.headers },
  });
  let body = {};
  try { body = await response.json(); } catch { /* server may return an HTML error page */ }
  if (!response.ok) {
    const section = {
      "/api/profile": "профиль",
      "/api/exercises": "каталог",
      "/api/reminders": "напоминания",
      "/api/plan": "план",
      "/api/workouts": "история",
    }[path.split("?")[0]];
    const fallback = response.status >= 500
      ? `Ошибка сервера (${response.status})${section ? ` · ${section}` : ""}.`
      : `Запрос не выполнен (${response.status}).`;
    throw new Error(body.error || fallback);
  }
  return body;
}

function showError(error) {
  statusEl.textContent = error.message;
  statusEl.classList.remove("success");
  statusEl.classList.add("visible");
}

async function loadReminderSettings() {
  try {
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const settings = await api("/api/reminders", timezone
      ? { method: "PUT", body: JSON.stringify({ timezone }) } : {});
    document.querySelector("#reminder-enabled").checked = settings.enabled;
    document.querySelector("#reminder-period").value = settings.period;
    document.querySelector("#reminder-timezone").textContent = `Часовой пояс · ${settings.timezone}`;
    reminderSettingsLoaded = true;
  } catch (error) {
    document.querySelector("#reminder-timezone").textContent = "Не удалось загрузить настройки напоминаний.";
  }
}

let toastTimeout;
function showSuccess(message) {
  const toast = document.querySelector("#save-toast");
  clearTimeout(toastTimeout);
  toast.classList.remove("visible");
  document.querySelector("#save-toast-text").textContent = message;
  void toast.offsetWidth;
  toast.classList.add("visible");
  toastTimeout = setTimeout(() => {
    toast.classList.remove("visible");
  }, 3200);
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
}

async function loadExerciseCatalog() {
  const result = await api("/api/exercises");
  exerciseCategories = result.categories;
  renderCategories();
}

function musclesForCategory(category) {
  return categoryMuscles[category] || [];
}

function makeMuscleFigure(activeMuscles = []) {
  const figure = document.querySelector("#muscle-figure-template").content.cloneNode(true).firstElementChild;
  figure.querySelectorAll("[data-muscle]").forEach((part) => {
    part.classList.toggle("active", activeMuscles.includes(part.dataset.muscle));
  });
  return figure;
}

function exerciseArtwork(exercise, muscles, mode = "card") {
  const images = exercise.images || {};
  const urls = (mode === "detail" ? [images.start, images.peak] : [images.preview || images.peak || images.start]).filter(Boolean);
  if (!urls.length) {
    const fallback = document.createElement("span");
    fallback.className = "exercise-art-fallback";
    fallback.append(makeMuscleFigure(muscles));
    return fallback;
  }
  const wrapper = document.createElement("span");
  wrapper.className = mode === "detail" ? "exercise-art-pair" : "exercise-artwork";
  for (const [index, url] of urls.entries()) {
    const image = document.createElement("img");
    image.src = mode === "card" ? `${url}?v=2` : url;
    image.alt = `${exercise.name}: ${index === 0 ? "положение в движении" : "начало упражнения"}`;
    image.loading = "lazy";
    image.onerror = () => {
      const fallback = document.createElement("span");
      fallback.className = "exercise-art-fallback";
      fallback.append(makeMuscleFigure(muscles));
      image.replaceWith(fallback);
    };
    wrapper.append(image);
  }
  return wrapper;
}

function renderCategories() {
  const grid = document.querySelector("#category-grid");
  grid.replaceChildren();
  for (const category of exerciseCategories) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "category-card";
    button.append(categoryArtwork(category));
    const copy = document.createElement("span");
    copy.className = "category-copy";
    copy.innerHTML = `<strong>${escapeHtml(category.name)}</strong><small>${category.exercises.length} упражнений</small>`;
    button.append(copy);
    const arrow = document.createElement("span");
    arrow.className = "category-arrow";
    arrow.textContent = "›";
    button.append(arrow);
    button.addEventListener("click", () => openCategory(category.id));
    grid.append(button);
  }
}

function openCategory(categoryId) {
  currentCategory = exerciseCategories.find((category) => category.id === categoryId);
  if (!currentCategory) return;
  document.querySelector("#category-grid").hidden = true;
  document.querySelector("#exercise-browser").hidden = false;
  document.querySelector("#browser-title").textContent = planPickerActive ? "Каталог" : currentCategory.name;
  closeLibraryRecord();
  const list = document.querySelector("#exercise-list");
  list.replaceChildren();
  for (const exercise of currentCategory.exercises) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "library-exercise";
    if (planPickerActive) button.classList.add("plan-picker-exercise");
    const muscles = exercise.custom ? musclesForCategory(currentCategory.id) : (exercise.muscles || []);
    const visual = document.createElement("span");
    visual.className = "library-exercise-visual";
    visual.append(exerciseArtwork(exercise, muscles));
    const copy = document.createElement("span");
    copy.className = "library-exercise-copy";
    const title = document.createElement("strong");
    title.textContent = exercise.name;
    copy.append(title);
    const arrow = document.createElement("b");
    const alreadyPlanned = weeklyPlan.some((item) => item.weekday === planTargetDay && item.category === currentCategory.id && item.name === exercise.name);
    arrow.textContent = planPickerActive ? (alreadyPlanned ? "✓" : "＋") : "›";
    if (planPickerActive) arrow.classList.add("plan-picker-plus");
    if (alreadyPlanned) button.classList.add("added-to-plan");
    button.append(visual, copy, arrow);
    button.addEventListener("click", () => {
      if (planPickerActive && alreadyPlanned) return;
      selectLibraryExercise(exercise);
    });
    list.append(button);
  }
}

function selectLibraryExercise(exercise) {
  entryStartedAt = Date.now();
  selectedExercise = exercise;
  recordPlanMode = planPickerActive;
  const detail = document.querySelector("#selected-exercise");
  const muscles = exercise.custom ? musclesForCategory(currentCategory.id) : (exercise.muscles || []);
  document.querySelector("#selected-figure").replaceChildren(exerciseArtwork(exercise, muscles));
  document.querySelector("#selected-exercise-name").textContent = exercise.name;
  document.querySelector("#selected-exercise-category").textContent = currentCategory.name;
  document.querySelector("#exercise-browser").classList.add("recording");
  document.querySelector("#catalog-heading").hidden = true;
  document.querySelector("#record-title").textContent = planPickerActive ? "Добавить в план" : "Данные тренировки";
  document.querySelector(".record-plan-day").hidden = !planPickerActive;
  document.querySelector(".record-date-title").hidden = planPickerActive;
  document.querySelector(".date-time-fields").hidden = planPickerActive;
  document.querySelector("#finish-exercise").hidden = planPickerActive;
  document.querySelector("#add-to-plan").hidden = !planPickerActive;
  document.querySelector("#record-plan-option").hidden = planPickerActive;
  const daySelect = document.querySelector("#plan-target-day");
  daySelect.replaceChildren(...weekdays.map((day, index) => new Option(day, String(index))));
  daySelect.value = String(planTargetDay);
  detail.hidden = false;
  document.querySelector("#exercise-log-date").value = dateForWeekday((new Date().getDay() + 6) % 7);
  document.querySelector("#exercise-log-notes").value = "";
  document.querySelector("#exercise-log-superset").checked = false;
  document.querySelector("#exercise-log-error").textContent = "";
  const logSets = document.querySelector("#exercise-log-sets");
  logSets.replaceChildren();
  addSet(logSets);
  if (!planPickerActive) loadPreviousSets(logSets, exercise.name, document.querySelector("#exercise-log-date").value);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function closeLibraryRecord() {
  recordPlanMode = false;
  document.querySelector("#selected-exercise").hidden = true;
  document.querySelector("#exercise-browser").classList.remove("recording");
  document.querySelector("#catalog-heading").hidden = false;
}
document.querySelector("#close-exercise-detail").addEventListener("click", closeLibraryRecord);
document.querySelector("#record-plan-option").addEventListener("click", () => {
  recordPlanMode = true;
  document.querySelector("#record-title").textContent = "Добавить в план";
  document.querySelector(".record-plan-day").hidden = false;
  document.querySelector(".record-date-title").hidden = true;
  document.querySelector(".date-time-fields").hidden = true;
  document.querySelector("#finish-exercise").hidden = true;
  document.querySelector("#record-plan-option").hidden = true;
  document.querySelector("#add-to-plan").hidden = false;
  document.querySelectorAll("#exercise-log-sets .complete-set").forEach((button) => { button.hidden = true; });
});

document.querySelector("#exercise-log-add-set").addEventListener("click", () => addSet(document.querySelector("#exercise-log-sets")));
document.querySelector("#exercise-log-date").addEventListener("change", () => {
  loadPreviousSets(document.querySelector("#exercise-log-sets"), selectedExercise?.name, document.querySelector("#exercise-log-date").value);
});

document.querySelector("#finish-exercise").addEventListener("click", async (event) => {
  if (!currentCategory || !selectedExercise) return;
  const button = event.currentTarget;
  const rows = [...document.querySelectorAll("#exercise-log-sets .set-row")];
  if (!rows.length) { document.querySelector("#exercise-log-error").textContent = "Добавь подход."; return; }
  for (const row of rows) for (const input of row.querySelectorAll("input")) if (!input.reportValidity()) return;
  const sets = rows.map((row) => ({
    reps: row.querySelector(".reps").value,
    weight: row.querySelector(".weight").value,
  }));
  const error = document.querySelector("#exercise-log-error");
  button.disabled = true;
  try {
    const response = await api("/api/workouts", { method: "POST", body: JSON.stringify({
      date: document.querySelector("#exercise-log-date").value,
      time: localClockTime(),
      exercises: [{
        name: selectedExercise.name,
        sets,
        notes: document.querySelector("#exercise-log-notes").value,
        is_superset: document.querySelector("#exercise-log-superset").checked,
      }],
    }) });
    if (!rows.every((row) => row.querySelector(".complete-set").classList.contains("completed"))) startTimer();
    closeLibraryRecord();
    switchTab("history");
    await loadHistory();
    showWorkoutResults(response.achievements, true);
  } catch (requestError) {
    error.textContent = requestError.message;
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#back-categories").addEventListener("click", () => {
  document.querySelector("#exercise-browser").hidden = true;
  document.querySelector("#category-grid").hidden = false;
  document.querySelector("#catalog-title").textContent = planPickerActive ? "Каталог" : "Категории";
});

document.querySelector("#library-add-custom").addEventListener("click", () => {
  const form = document.querySelector("#library-custom-form");
  form.hidden = false;
  document.querySelector("#library-custom-name").focus();
});
document.querySelector("#library-cancel-custom").addEventListener("click", () => {
  document.querySelector("#library-custom-form").hidden = true;
  document.querySelector("#library-custom-error").textContent = "";
});
document.querySelector("#library-save-custom").addEventListener("click", async () => {
  const name = document.querySelector("#library-custom-name").value.trim();
  const error = document.querySelector("#library-custom-error");
  if (!name) { error.textContent = "Введи название упражнения."; return; }
  try {
    await api("/api/exercises", { method: "POST", body: JSON.stringify({ name, category: currentCategory.id }) });
    await loadExerciseCatalog();
    openCategory(currentCategory.id);
    document.querySelector("#library-custom-name").value = "";
    document.querySelector("#library-custom-form").hidden = true;
    showSuccess("Личное упражнение добавлено в твою библиотеку.");
  } catch (requestError) { error.textContent = requestError.message; }
});

document.querySelector("#add-to-plan").addEventListener("click", async () => {
  if (!currentCategory || !selectedExercise) return;
  planTargetDay = Number(document.querySelector("#plan-target-day").value);
  const rows = [...document.querySelectorAll("#exercise-log-sets .set-row")];
  const sets = [];
  for (const row of rows) {
    const reps = row.querySelector(".reps");
    const weight = row.querySelector(".weight");
    if (!reps.value && !weight.value) continue;
    if (!reps.reportValidity() || !weight.reportValidity()) return;
    sets.push({ reps: Number(reps.value), weight: Number(weight.value) });
  }
  const button = document.querySelector("#add-to-plan");
  button.disabled = true;
  try {
    await api("/api/plan", { method: "POST", body: JSON.stringify({
      weekday: planTargetDay, category: currentCategory.id, name: selectedExercise.name, sets,
      notes: document.querySelector("#exercise-log-notes").value,
      is_superset: document.querySelector("#exercise-log-superset").checked,
    }) });
    await loadWeeklyPlan();
    selectedPlanDay = planTargetDay;
    if (planPickerActive) document.querySelector("#cancel-plan-picker").click();
    else { closeLibraryRecord(); switchTab("workouts"); }
    showSuccess(`${selectedExercise.name} добавлено в план на ${weekdays[planTargetDay].toLowerCase()}.`);
  } catch (error) { document.querySelector("#exercise-log-error").textContent = error.message; }
  finally { button.disabled = false; }
});

function switchTab(tabName) {
  if (!onboardingComplete && tabName !== "profile") tabName = "profile";
  document.querySelectorAll(".nav-item").forEach((button) => button.classList.toggle("active", button.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    const active = panel.dataset.panel === tabName;
    panel.hidden = !active;
    panel.classList.toggle("active", active);
  });
  statusEl.classList.remove("visible");
  if (tabName === "workouts") loadWeeklyPlan();
  if (tabName === "history") loadHistory();
  if (tabName === "stats") loadHistory();
  if (tabName === "profile" && !savedProfile) loadProfile();
}

document.querySelectorAll(".nav-item").forEach((button) => button.addEventListener("click", () => {
  if (button.dataset.tab === "history") historyDateFilter = null;
  switchTab(button.dataset.tab);
}));

async function loadWeeklyPlan() {
  try {
    const result = await api("/api/plan");
    weeklyPlan = result.plan;
    renderWeeklyPlan();
  } catch (error) { showError(error); }
}

function renderWeeklyPlan() {
  const days = document.querySelector("#plan-days");
  days.replaceChildren();
  const shortDays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
  weekdays.forEach((day, index) => {
    const items = weeklyPlan.filter((item) => item.weekday === index);
    const button = document.createElement("button");
    button.type = "button";
    button.className = `plan-day${selectedPlanDay === index ? " active" : ""}`;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", String(selectedPlanDay === index));
    button.innerHTML = `<strong>${shortDays[index]}</strong><span>${items.length}</span>`;
    button.addEventListener("click", () => { selectedPlanDay = index; renderWeeklyPlan(); });
    days.append(button);
  });
  const items = weeklyPlan.filter((item) => item.weekday === selectedPlanDay);
  document.querySelector("#plan-day-title").textContent = weekdays[selectedPlanDay];
  document.querySelector("#plan-day-count").textContent = items.length;
  const list = document.querySelector("#plan-exercises");
  list.replaceChildren();
  document.querySelector("#plan-empty").hidden = items.length > 0;
  list.hidden = items.length === 0;
  for (const item of items) {
    const row = document.createElement("div");
    row.className = "planned-exercise";
    const visual = listExerciseVisual(item.name, item.category);
    const name = document.createElement("span");
    name.className = "planned-exercise-name";
    name.textContent = item.name;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "×";
    remove.setAttribute("aria-label", `Убрать ${item.name} из плана`);
    remove.hidden = !planEditMode;
    remove.addEventListener("click", () => deletePlanExercise(item.id));
    row.append(visual, name, remove);
    list.append(row);
  }
  if (items.length) {
    const startButton = document.createElement("button");
    startButton.type = "button";
    startButton.className = "primary plan-start-workout";
    startButton.textContent = "Начать тренировку";
    startButton.addEventListener("click", () => openWorkoutForm({ weekday: selectedPlanDay, planned: items }));
    list.append(startButton);
  }
  document.querySelector("#plan-edit").textContent = planEditMode ? "Готово" : "Изменить　•••";
}

function listExerciseVisual(name, categoryId = null) {
  const category = categoryId
    ? exerciseCategories.find((group) => group.id === categoryId)
    : exerciseCategories.find((group) => group.exercises.some((entry) => entry.name === name));
  const exercise = category?.exercises.find((entry) => entry.name === name);
  const visual = document.createElement("span");
  visual.className = "planned-exercise-visual";
  if (exercise && !exercise.custom) visual.append(exerciseArtwork(exercise, exercise.muscles || []));
  else if (category) visual.append(categoryArtwork(category));
  else {
    visual.classList.add("exercise-visual-placeholder");
    visual.textContent = "◇";
  }
  return visual;
}

function openPlanCatalog() {
  planTargetDay = selectedPlanDay;
  planPickerActive = true;
  document.querySelector("#catalog-title").textContent = "Каталог";
  document.querySelector("#catalog-note").textContent = `Добавь упражнения на ${weekdays[selectedPlanDay].toLowerCase()}`;
  document.querySelector("#cancel-plan-picker").hidden = false;
  document.querySelector("#exercise-browser").hidden = true;
  document.querySelector("#category-grid").hidden = false;
  switchTab("exercises");
}

document.querySelector("#plan-add").addEventListener("click", openPlanCatalog);
document.querySelector("#plan-add-empty").addEventListener("click", openPlanCatalog);
document.querySelector("#plan-edit").addEventListener("click", () => { planEditMode = !planEditMode; renderWeeklyPlan(); });
document.querySelector("#cancel-plan-picker").addEventListener("click", () => {
  planPickerActive = false;
  closeLibraryRecord();
  document.querySelector("#cancel-plan-picker").hidden = true;
  document.querySelector("#catalog-title").textContent = "Категории";
  document.querySelector("#catalog-note").textContent = "Выберите группу мышц";
  document.querySelector("#exercise-browser").hidden = true;
  document.querySelector("#category-grid").hidden = false;
  switchTab("workouts");
});

async function deletePlanExercise(planId) {
  try { await api(`/api/plan/${planId}`, { method: "DELETE" }); await loadWeeklyPlan(); }
  catch (error) { showError(error); }
}

async function loadHistory() {
  try {
    const workouts = await api("/api/workouts");
    historyWorkouts = workouts;
    renderHistory(workouts);
    renderStatistics(workouts);
  } catch (error) { showError(error); }
}

function renderHistory(workouts) {
  const filter = document.querySelector("#history-filter");
  filter.hidden = !historyDateFilter;
  document.querySelector("#history-filter-label").textContent = historyDateFilter
    ? formatVisitDate(historyDateFilter) : "";
  if (historyDateFilter) workouts = workouts.filter((workout) => workout.date === historyDateFilter);
  document.querySelector("#count").textContent = workouts.length;
  const historyEl = document.querySelector("#history");
  if (!workouts.length) {
    historyEl.innerHTML = '<div class="empty"><span>✳</span><strong>Пока нет тренировок</strong><p>Запиши первую тренировку — история начнётся здесь.</p></div>';
    return;
  }
  historyEl.innerHTML = workouts.map((workout) => {
    const dateText = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" }).format(new Date(`${workout.date}T12:00:00`));
    const details = workout.exercises.map((exercise) => `<div class="history-exercise"><div class="history-exercise-copy"><strong>${escapeHtml(exercise.name)}${exercise.is_superset ? " · суперсет" : ""}</strong><span>${exercise.sets.map((set) => `${set.reps} × ${set.weight} кг`).join(" · ")}</span>${exercise.notes ? `<small>${escapeHtml(exercise.notes)}</small>` : ""}</div></div>`).join("");
    return `<article class="workout-card"><div class="workout-date"><span>${dateText}${workout.time ? ` · ${escapeHtml(workout.time)}` : ""}</span><button type="button" class="edit-workout" data-id="${workout.id}" aria-label="Изменить тренировку">✎ Изменить</button></div>${details}</article>`;
  }).join("");
  historyEl.querySelectorAll(".workout-card").forEach((card, workoutIndex) => {
    card.querySelectorAll(".history-exercise").forEach((row, exerciseIndex) => {
      row.prepend(listExerciseVisual(workouts[workoutIndex].exercises[exerciseIndex].name));
    });
  });
}

document.querySelector("#clear-history-filter").addEventListener("click", () => {
  historyDateFilter = null;
  renderHistory(historyWorkouts);
});

document.querySelector("#history").addEventListener("click", (event) => {
  const button = event.target.closest(".edit-workout");
  if (!button) return;
  const workout = historyWorkouts.find((item) => String(item.id) === button.dataset.id);
  if (workout) openWorkoutForm({ workout });
});

function renderStatistics(workouts) {
  renderVisitCalendar(workouts);
  const totalSets = workouts.reduce((sum, workout) => sum + workout.exercises.reduce((inner, exercise) => inner + exercise.sets.length, 0), 0);
  const volume = workouts.reduce((sum, workout) => sum + workout.exercises.reduce((inner, exercise) => inner + exercise.sets.reduce((setSum, set) => setSum + Number(set.reps) * Number(set.weight), 0), 0), 0);
  document.querySelector("#stats-summary").innerHTML = [
    [workouts.length, "тренировок"], [totalSets, "подходов"], [`${(volume / 1000).toLocaleString("ru-RU", { maximumFractionDigits: 3 })} т`, "Поднято за всё время"],
  ].map(([value, label]) => `<article class="stat-card"><strong>${value}</strong><span>${label}</span></article>`).join("");
  const activity = document.querySelector("#weekly-activity");
  const today = new Date();
  const points = Array.from({ length: 7 }, (_, offset) => {
    const date = new Date(today);
    date.setDate(today.getDate() - (6 - offset));
    const key = date.toLocaleDateString("en-CA");
    const count = workouts.filter((workout) => workout.date === key).length;
    return { day: new Intl.DateTimeFormat("ru-RU", { weekday: "short" }).format(date), count };
  });
  const max = Math.max(1, ...points.map((point) => point.count));
  activity.innerHTML = points.map((point) => `<div class="activity-day"><span class="activity-bar-wrap"><i style="height:${Math.max(point.count ? 18 : 5, point.count / max * 100)}%"></i></span><small>${point.day}</small></div>`).join("");
  const lastWorkout = workouts[0];
  document.querySelector("#last-workout-stats").textContent = lastWorkout ? `${lastWorkout.date}: ${lastWorkout.exercises.length} упражнений` : "Добавь тренировку, чтобы увидеть статистику.";
}

function visitDateKey(date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function formatVisitDate(key) {
  return new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" })
    .format(new Date(`${key}T12:00:00`));
}

function renderVisitCalendar(workouts) {
  const counts = new Map();
  for (const workout of workouts) counts.set(workout.date, (counts.get(workout.date) || 0) + 1);
  const year = visitMonth.getFullYear();
  const month = visitMonth.getMonth();
  document.querySelector("#visit-month").textContent = new Intl.DateTimeFormat("ru-RU", {
    month: "long", year: "numeric",
  }).format(visitMonth).replace(/\s*г\.$/, "");
  const grid = document.querySelector("#visit-grid");
  grid.replaceChildren();
  for (const day of ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]) {
    const label = document.createElement("span");
    label.className = "visit-weekday";
    label.textContent = day;
    grid.append(label);
  }
  const offset = (new Date(year, month, 1).getDay() + 6) % 7;
  const days = new Date(year, month + 1, 0).getDate();
  const cells = Math.ceil((offset + days) / 7) * 7;
  const today = visitDateKey(new Date());
  for (let index = 0; index < cells; index++) {
    const date = new Date(year, month, index - offset + 1);
    const key = visitDateKey(date);
    const inMonth = date.getMonth() === month;
    const count = counts.get(key) || 0;
    const cell = document.createElement(inMonth && count ? "button" : "span");
    cell.className = "visit-day";
    cell.textContent = date.getDate();
    if (!inMonth) cell.classList.add("outside");
    if (key === today) { cell.classList.add("today"); cell.setAttribute("aria-current", "date"); }
    if (inMonth && count) {
      cell.type = "button";
      cell.classList.add("visited");
      cell.setAttribute("aria-label", `${formatVisitDate(key)} · записей: ${count}`);
      cell.setAttribute("aria-pressed", String(key === visitSelectedDate));
      cell.addEventListener("click", () => { visitSelectedDate = key; renderVisitCalendar(historyWorkouts); });
    }
    grid.append(cell);
  }
  const selection = document.querySelector("#visit-selection");
  selection.replaceChildren();
  selection.hidden = !visitSelectedDate || !counts.has(visitSelectedDate);
  if (!selection.hidden) {
    const label = document.createElement("strong");
    label.textContent = `${formatVisitDate(visitSelectedDate)} · записей: ${counts.get(visitSelectedDate)}`;
    const open = document.createElement("button");
    open.type = "button";
    open.textContent = "Открыть в истории";
    open.addEventListener("click", () => { historyDateFilter = visitSelectedDate; switchTab("history"); });
    selection.append(label, open);
  }
}

function changeVisitMonth(delta) {
  visitMonth = new Date(visitMonth.getFullYear(), visitMonth.getMonth() + delta, 1);
  visitSelectedDate = null;
  renderVisitCalendar(historyWorkouts);
}
document.querySelector("#visit-prev").addEventListener("click", () => changeVisitMonth(-1));
document.querySelector("#visit-next").addEventListener("click", () => changeVisitMonth(1));

function loadProfile() {
  if (profileLoading) return profileLoading;
  profileLoading = api("/api/profile").then((profile) => {
    savedProfile = profile;
    renderProfile(profile);
    return true;
  }).catch((error) => {
    showError(error);
    return false;
  }).finally(() => { profileLoading = null; });
  return profileLoading;
}

function renderProfile(profile) {
    const name = profile.name || [profile.first_name, profile.last_name].filter(Boolean).join(" ") || "Профиль Telegram";
    document.querySelector("#profile-name").textContent = name;
    document.querySelector("#profile-username").textContent = `${profile.age ? `Возраст ${profile.age}` : "Возраст не указан"}${profile.username ? ` · @${profile.username}` : ""}`;
    document.querySelector("#profile-avatar").textContent = (profile.first_name?.[0] || "G").toUpperCase();
    document.querySelector("#profile-display-name").value = profile.name || "";
    document.querySelector("#profile-gender").value = profile.gender || "";
    document.querySelector("#profile-age").value = profile.age ?? "";
    document.querySelector("#nutrition-activity").value = profile.activity_level ?? "";
    document.querySelector("#profile-weight").value = profile.weight_kg ?? "";
    document.querySelector("#profile-height").value = profile.height_cm ?? "";
    document.querySelector("#profile-target-weight").value = profile.target_weight_kg ?? "";
    document.querySelector("#rest-enabled").checked = profile.rest_enabled ?? true;
    document.querySelector("#rest-seconds").value = profile.rest_seconds ?? 90;
    document.querySelector("#overview-age").textContent = profile.age ? `${profile.age} лет` : "—";
    document.querySelector("#overview-height").textContent = profile.height_cm ? `${profile.height_cm} см` : "—";
    document.querySelector("#overview-gender").textContent = profile.gender === "male" ? "Мужской" : profile.gender === "female" ? "Женский" : "—";
    document.querySelector("#overview-weight").textContent = profile.weight_kg ? `${Number(profile.weight_kg).toFixed(1)} кг` : "—";
    document.querySelector("#overview-target").textContent = profile.target_weight_kg ? `${Number(profile.target_weight_kg).toFixed(1)} кг` : "—";
    const complete = Boolean(profile.gender && profile.name && profile.age && profile.weight_kg && profile.height_cm && profile.activity_level);
    if (!complete) {
      onboardingComplete = false;
      profileEditMode = true;
      document.querySelectorAll(".nav-item").forEach((button) => button.classList.toggle("active", button.dataset.tab === "profile"));
      document.querySelectorAll(".tab-panel").forEach((panel) => { panel.hidden = panel.dataset.panel !== "profile"; panel.classList.toggle("active", panel.dataset.panel === "profile"); });
      document.querySelector("#profile-status").textContent = "Заполни данные и выбери уровень активности.";
    } else {
      onboardingComplete = true;
      profileEditMode = false;
    }
    setProfileMode(profileEditMode, complete);
}

function setProfileMode(editing, complete) {
  profileEditMode = editing;
  document.querySelector("#profile-form").hidden = !editing;
  document.querySelector("#profile-overview").hidden = editing || !complete;
  document.querySelector("#edit-profile").hidden = !complete || editing;
  document.querySelector("#cancel-profile-edit").hidden = !complete || !editing;
}

document.querySelector("#edit-profile").addEventListener("click", () => {
  document.querySelector("#profile-status").textContent = "";
  setProfileMode(true, true);
});
document.querySelector("#cancel-profile-edit").addEventListener("click", () => {
  if (savedProfile && !profileSaving) {
    renderProfile(savedProfile);
    document.querySelector("#profile-status").textContent = "";
  }
});

function normalizeWeight(input, optional = false) {
  const raw = input.value.trim().replace(",", ".");
  if (!raw && optional) return "";
  if (!/^\d+(\.\d{1,2})?$/.test(raw) || Number(raw) < 20 || Number(raw) > 500) {
    input.setCustomValidity("Укажи вес от 20 до 500 кг, например 75,5.");
    input.reportValidity();
    return null;
  }
  input.setCustomValidity("");
  return raw;
}

for (const selector of ["#profile-weight", "#profile-target-weight"]) {
  const input = document.querySelector(selector);
  input.addEventListener("input", () => input.setCustomValidity(""));
}

document.querySelector("#profile-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (profileSaving) return;
  const form = event.currentTarget;
  const message = document.querySelector("#profile-status");
  const weight = normalizeWeight(document.querySelector("#profile-weight"));
  if (weight === null) return;
  const targetWeight = normalizeWeight(document.querySelector("#profile-target-weight"), true);
  if (targetWeight === null) return;
  const payload = {
    name: document.querySelector("#profile-display-name").value.trim(),
    gender: document.querySelector("#profile-gender").value,
    age: document.querySelector("#profile-age").value,
    activity_level: document.querySelector("#nutrition-activity").value,
    weight_kg: weight,
    height_cm: document.querySelector("#profile-height").value,
    target_weight_kg: targetWeight,
    goal: savedProfile?.goal || "",
    rest_enabled: document.querySelector("#rest-enabled").checked,
    rest_seconds: Number(document.querySelector("#rest-seconds").value),
  };
  profileSaving = true;
  const controls = [...form.querySelectorAll("input, select, button")];
  controls.forEach((control) => { control.disabled = true; });
  message.textContent = "Сохраняем…";
  try {
    await api("/api/profile", { method: "PUT", body: JSON.stringify(payload) });
    if (reminderSettingsLoaded) {
      try {
        await api("/api/reminders", { method: "PUT", body: JSON.stringify({
          enabled: document.querySelector("#reminder-enabled").checked,
          period: document.querySelector("#reminder-period").value,
        }) });
      } catch (error) {
        message.textContent = `Профиль сохранён. Напоминания: ${error.message}`;
        await loadProfile();
        return;
      }
    }
    const refreshed = await loadProfile();
    if (!payload.rest_enabled) stopTimer();
    message.textContent = refreshed ? "Профиль сохранён." : "Профиль сохранён. Обнови страницу, чтобы увидеть изменения.";
  } catch (error) { message.textContent = error.message; }
  finally {
    profileSaving = false;
    controls.forEach((control) => { control.disabled = false; });
  }
});

const restTimer = document.querySelector("#rest-timer");
let timerRequests = Promise.resolve();
let timerRevision = 0;
function updateServerTimer(seconds) {
  const revision = ++timerRevision;
  restDeadline = seconds ? Date.now() + seconds * 1000 : 0;
  renderTimer();
  timerRequests = timerRequests.catch(() => {}).then(async () => {
    try {
      const result = await api("/api/rest-timer", seconds
        ? { method: "PUT", body: JSON.stringify({ seconds }) }
        : { method: "DELETE" });
      if (revision === timerRevision) { restDeadline = result.deadline_ms; renderTimer(); }
    } catch (error) {
      if (revision === timerRevision) { restDeadline = 0; renderTimer(); showError(error); }
    }
  });
}
async function loadServerTimer() {
  const revision = timerRevision;
  try {
    const result = await api("/api/rest-timer");
    if (revision === timerRevision) { restDeadline = result.deadline_ms || 0; renderTimer(); }
  } catch { /* The timer is optional while the server is unavailable. */ }
}
function renderTimer() {
  if (!restDeadline) { restTimer.hidden = true; return; }
  restTimer.hidden = false;
  const remaining = Math.max(0, Math.ceil((restDeadline - Date.now()) / 1000));
  document.querySelector("#rest-clock").textContent = remaining
    ? `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")}` : "Готово";
}
function stopTimer() { updateServerTimer(0); }
function startTimer() {
  if (document.querySelector("#rest-enabled").checked === false || savedProfile?.rest_enabled === false) return;
  const seconds = Math.max(15, Math.min(900, Number(savedProfile?.rest_seconds) || 90));
  updateServerTimer(seconds);
}
function adjustTimer(seconds) {
  if (!restDeadline) return;
  const remaining = Math.ceil((restDeadline - Date.now()) / 1000);
  updateServerTimer(Math.max(1, Math.min(900, remaining + seconds)));
}
renderTimer();
setInterval(renderTimer, 500);
document.addEventListener("visibilitychange", renderTimer);
document.querySelector("#timer-minus").addEventListener("click", () => adjustTimer(-15));
document.querySelector("#timer-plus").addEventListener("click", () => adjustTimer(15));
document.querySelector("#timer-stop").addEventListener("click", stopTimer);
const timerSettings = document.querySelector("#rest-seconds");
document.querySelector("#rest-minus").addEventListener("click", () => { timerSettings.value = Math.max(15, Number(timerSettings.value) - 15); });
document.querySelector("#rest-plus").addEventListener("click", () => { timerSettings.value = Math.min(900, Number(timerSettings.value) + 15); });

async function loadPreviousSets(container, name, before) {
  const token = {};
  container.previousRequest = token;
  container.previousSets = [];
  applyPreviousHints(container);
  if (!name || !before) return;
  try {
    const query = new URLSearchParams({ name, before });
    const result = await api(`/api/workouts/previous?${query}`);
    if (container.previousRequest !== token) return;
    container.previousSets = result.sets || [];
    applyPreviousHints(container);
  } catch { /* Hints are optional. */ }
}
function applyPreviousHints(container) {
  [...container.querySelectorAll(".set-row")].forEach((row, index) => {
    const previous = container.previousSets?.[index];
    row.querySelector(".reps").placeholder = previous ? String(previous.reps) : "";
    row.querySelector(".weight").placeholder = previous ? String(previous.weight) : "";
  });
}
function addSet(container, reps = "", weight = "") {
  const row = document.createElement("div");
  row.className = "set-row record-set";
  row.innerHTML = `<div class="record-set-head"><span>Подход <b class="set-number"></b></span><div class="record-set-actions"><button type="button" class="complete-set" aria-label="Отметить подход выполненным">✓</button><button type="button" class="remove-set" aria-label="Удалить подход">×</button></div></div><label>Вес (кг)<input class="weight" type="number" min="0" max="10000" step="any" required></label><label>Повторы<input class="reps" type="number" min="1" max="1000" required></label>`;
  if (recordPlanMode && container.id === "exercise-log-sets") row.querySelector(".complete-set").hidden = true;
  row.querySelector(".reps").value = reps;
  row.querySelector(".weight").value = weight;
  row.querySelector(".complete-set").addEventListener("click", (event) => {
    const button = event.currentTarget;
    if (button.classList.contains("completed")) { button.classList.remove("completed"); return; }
    for (const input of row.querySelectorAll("input")) if (!input.reportValidity()) return;
    button.classList.add("completed");
    if (editingWorkoutId === null) startTimer();
  });
  row.querySelectorAll("input").forEach((input) => input.addEventListener("input", () => {
    row.querySelector(".complete-set").classList.remove("completed");
  }));
  row.querySelector(".remove-set").addEventListener("click", () => { row.remove(); renumberSets(container); });
  container.append(row);
  renumberSets(container);
  applyPreviousHints(container);
}

function renumberSets(container) {
  [...container.children].forEach((row, index) => { row.querySelector(".set-number").textContent = index + 1; });
}

function selectedCategory(card) {
  return exerciseCategories.find((category) => category.id === card.querySelector(".exercise-category").value);
}

function updateWorkoutAnatomy(card) {
  const category = selectedCategory(card);
  const exercise = category?.exercises.find((item) => item.name === card.querySelector(".exercise-name").value);
  const muscles = exercise?.custom ? musclesForCategory(category.id) : (exercise?.muscles || []);
  card.querySelector(".anatomy-title").textContent = exercise?.name || "Выбери упражнение";
  card.querySelector(".anatomy .body-map").replaceWith(makeMuscleFigure(muscles));
}

function renderWorkoutOptions(card, selectedName = "") {
  const category = selectedCategory(card);
  const select = card.querySelector(".exercise-name");
  select.replaceChildren(new Option("Выбери упражнение", ""));
  for (const exercise of category?.exercises || []) select.add(new Option(exercise.custom ? `${exercise.name} · личное` : exercise.name, exercise.name));
  if (selectedName && ![...select.options].some((option) => option.value === selectedName)) select.add(new Option(selectedName, selectedName));
  select.value = selectedName;
  updateWorkoutAnatomy(card);
}

function addExercise(categoryId = "", exerciseName = "") {
  const element = document.querySelector("#exercise-template").content.cloneNode(true);
  const card = element.querySelector(".exercise-card");
  const sets = card.querySelector(".sets");
  const categorySelect = card.querySelector(".exercise-category");
  for (const category of exerciseCategories) categorySelect.add(new Option(category.name, category.id));
  const refreshHints = () => loadPreviousSets(sets, card.querySelector(".exercise-name").value, document.querySelector("#workout-date").value);
  categorySelect.addEventListener("change", () => { renderWorkoutOptions(card); refreshHints(); });
  card.querySelector(".exercise-name").addEventListener("change", () => { updateWorkoutAnatomy(card); refreshHints(); });
  card.querySelector(".add-set").addEventListener("click", () => addSet(sets));
  card.querySelector(".remove-exercise").addEventListener("click", () => card.remove());
  const customForm = card.querySelector(".custom-exercise-form");
  card.querySelector(".add-custom-exercise").addEventListener("click", () => { customForm.hidden = false; card.querySelector(".custom-exercise-name").focus(); });
  card.querySelector(".cancel-custom-exercise").addEventListener("click", () => { customForm.hidden = true; card.querySelector(".custom-exercise-error").textContent = ""; });
  card.querySelector(".save-custom-exercise").addEventListener("click", async () => {
    const name = card.querySelector(".custom-exercise-name").value.trim();
    const error = card.querySelector(".custom-exercise-error");
    if (!name) { error.textContent = "Введи название упражнения."; return; }
    try {
      await api("/api/exercises", { method: "POST", body: JSON.stringify({ name, category: categorySelect.value }) });
      await loadExerciseCatalog();
      categorySelect.value = categorySelect.value;
      renderWorkoutOptions(card, name);
      refreshHints();
      card.querySelector(".custom-exercise-name").value = "";
      customForm.hidden = true;
    } catch (requestError) { error.textContent = requestError.message; }
  });
  categorySelect.value = exerciseCategories.some((item) => item.id === categoryId) ? categoryId : (exerciseCategories[0]?.id || "");
  renderWorkoutOptions(card, exerciseName);
  addSet(sets);
  exerciseList.append(card);
  refreshHints();
  return card;
}

function dateForWeekday(weekday) {
  const date = new Date();
  const today = (date.getDay() + 6) % 7;
  date.setDate(date.getDate() + (weekday - today + 7) % 7);
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60_000).toISOString().slice(0, 10);
}

function localClockTime() {
  const now = new Date();
  return `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
}

function openWorkoutForm({ weekday = null, planned = [], workout = null } = {}) {
  entryStartedAt = Date.now();
  editingWorkoutId = workout?.id ?? null;
  document.querySelector("#workout-form-title").textContent = workout ? "Изменить тренировку" : "Записать тренировку";
  document.querySelector('#workout-form [type="submit"]').textContent = workout ? "Сохранить изменения" : "Сохранить тренировку";
  document.querySelector("#delete-workout").hidden = !workout;
  document.querySelector("#delete-workout").disabled = false;
  exerciseList.replaceChildren();
  document.querySelector("#workout-error").textContent = "";
  document.querySelector("#workout-date").value = workout?.date || (weekday === null ? dateForWeekday((new Date().getDay() + 6) % 7) : dateForWeekday(weekday));
  editingWorkoutTime = workout?.time || "";
  if (!dialog.open) { dialog.prepend(restTimer); dialog.showModal(); }
  if (workout) workout.exercises.forEach((item) => {
      const category = exerciseCategories.find((group) => group.exercises.some((exercise) => exercise.name === item.name));
      const card = addExercise(category?.id || "", item.name);
      const sets = card.querySelector(".sets");
      sets.replaceChildren();
      item.sets.forEach((set) => addSet(sets, set.reps, set.weight));
      card.querySelector(".workout-exercise-notes").value = item.notes || "";
      card.querySelector(".workout-exercise-superset").checked = Boolean(item.is_superset);
  });
  else if (planned.length) planned.forEach((item) => {
    const card = addExercise(item.category, item.name);
    if (item.sets?.length) {
      const sets = card.querySelector(".sets");
      sets.replaceChildren();
      item.sets.forEach((set) => addSet(sets, set.reps, set.weight));
    }
    card.querySelector(".workout-exercise-notes").value = item.notes || "";
    card.querySelector(".workout-exercise-superset").checked = Boolean(item.is_superset);
  });
  else addExercise();
}

document.querySelector("#open-form").addEventListener("click", () => openWorkoutForm());
document.querySelector("#close-form").addEventListener("click", () => dialog.close());
function confirmWorkoutDeletion() {
  const message = "Удалить тренировку со всеми упражнениями и подходами? Это действие нельзя отменить.";
  if (tg?.showConfirm) return new Promise((resolve) => tg.showConfirm(message, resolve));
  return Promise.resolve(window.confirm(message));
}
document.querySelector("#delete-workout").addEventListener("click", async (event) => {
  const id = editingWorkoutId;
  const button = event.currentTarget;
  if (id === null || button.disabled) return;
  button.disabled = true;
  if (!await confirmWorkoutDeletion()) { button.disabled = false; return; }
  const submit = document.querySelector('#workout-form [type="submit"]');
  const error = document.querySelector("#workout-error");
  submit.disabled = true;
  try {
    await api(`/api/workouts/${id}`, { method: "DELETE" });
    dialog.close();
    switchTab("history");
    await loadHistory();
    showSuccess("Тренировка удалена.");
  } catch (requestError) { error.textContent = requestError.message; }
  finally { button.disabled = false; submit.disabled = false; }
});
dialog.addEventListener("close", () => { document.body.append(restTimer); editingWorkoutId = null; });
document.querySelector("#workout-date").addEventListener("change", () => {
  exerciseList.querySelectorAll(".exercise-card").forEach((card) => {
    loadPreviousSets(card.querySelector(".sets"), card.querySelector(".exercise-name").value, document.querySelector("#workout-date").value);
  });
});
document.querySelector("#add-exercise").addEventListener("click", () => addExercise());

document.querySelector("#workout-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = event.currentTarget.querySelector('[type="submit"]');
  const exercises = [...exerciseList.querySelectorAll(".exercise-card")].map((card) => ({
    name: card.querySelector(".exercise-name").value.trim(),
    notes: card.querySelector(".workout-exercise-notes").value,
    is_superset: card.querySelector(".workout-exercise-superset").checked,
    sets: [...card.querySelectorAll(".set-row")].map((row) => ({ reps: row.querySelector(".reps").value, weight: row.querySelector(".weight").value })),
  }));
  submit.disabled = true;
  try {
    const path = editingWorkoutId === null ? "/api/workouts" : `/api/workouts/${editingWorkoutId}`;
    const response = await api(path, { method: editingWorkoutId === null ? "POST" : "PUT", body: JSON.stringify({ date: document.querySelector("#workout-date").value, time: editingWorkoutId === null ? localClockTime() : editingWorkoutTime, exercises }) });
    if (editingWorkoutId === null && [...exerciseList.querySelectorAll(".complete-set")].some((button) => !button.classList.contains("completed"))) startTimer();
    const wasEditing = editingWorkoutId !== null;
    document.querySelector("#workout-error").textContent = "";
    dialog.close();
    switchTab("history");
    await loadHistory();
    if (wasEditing) showSuccess("Изменения сохранены.");
    else showWorkoutResults(response.achievements, false);
  } catch (error) { document.querySelector("#workout-error").textContent = error.message; }
  finally { submit.disabled = false; }
});

const resultDialog = document.querySelector("#workout-result");
const trophyIcon = `<svg viewBox="0 0 48 48" aria-hidden="true"><path fill="currentColor" d="M13 5h22v5h7v5c0 7-4 11-11 13-2 3-4 5-7 5s-6-2-8-5C9 26 5 22 5 15v-5h8zm0 9H9v1c0 5 2 8 6 10-1-3-2-7-2-11zm22 0c0 4-1 8-2 11 4-2 6-5 6-10v-1zM21 31h6v7h7v5H14v-5h7z"/></svg>`;
const checkIcon = `<svg viewBox="0 0 48 48" aria-hidden="true"><path d="M9 25l10 10L40 12" fill="none" stroke="currentColor" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const resultNumber = (value) => Number(value).toLocaleString("ru-RU", { maximumFractionDigits: 2 });

function showWorkoutResults(items, fromCatalog) {
  if (!items?.length) { showSuccess("Тренировка сохранена."); return; }
  resultItems = items;
  resultIndex = 0;
  resultFromCatalog = fromCatalog;
  const seconds = Math.max(0, Math.floor((Date.now() - entryStartedAt) / 1000));
  document.querySelector("#result-entry-time").textContent = `Время заполнения · ${Math.floor(seconds / 60)} мин ${seconds % 60} сек`;
  renderWorkoutResult();
  resultDialog.showModal();
}

function renderWorkoutResult() {
  const item = resultItems[resultIndex];
  const first = item.kind === "first";
  const record = item.kind === "record";
  resultDialog.dataset.kind = item.kind;
  document.querySelector("#result-symbol").innerHTML = first || record ? trophyIcon : checkIcon;
  document.querySelector("#result-title").textContent = first ? "Первый результат!" : record ? "Новый рекорд!" : "Сохранено!";
  document.querySelector("#result-name").textContent = item.name;
  const records = document.querySelector("#result-records");
  records.replaceChildren();
  records.hidden = !first && !record;
  if (first || record) {
    const heading = document.createElement("strong");
    heading.textContent = first ? "◎  Первый результат в упражнении" : "🏆  Личные рекорды";
    records.append(heading);
    for (const entry of item.records) {
      const row = document.createElement("div");
      row.className = "result-record-row";
      const label = document.createElement("span");
      const unit = "кг";
      label.textContent = entry.metric === "weight" ? "Максимальный вес" : "Объём упражнения";
      const previous = document.createElement("small");
      previous.textContent = `Было: ${resultNumber(entry.previous)} ${unit}`;
      label.append(previous);
      const value = document.createElement("b");
      value.textContent = `${resultNumber(entry.current)} ${unit}`;
      row.append(label, value);
      records.append(row);
    }
  }
  const metrics = document.querySelector("#result-metrics");
  metrics.replaceChildren();
  for (const [value, label] of [[item.sets, "подходов"], [`${resultNumber(item.weight)} кг`, "макс. вес"],
    [item.reps, "повторов"], [`${resultNumber(item.volume)} кг`, "объём"]]) {
    const cell = document.createElement("div");
    const number = document.createElement("strong");
    const caption = document.createElement("small");
    number.textContent = value;
    caption.textContent = label;
    cell.append(number, caption);
    metrics.append(cell);
  }
  const more = resultIndex < resultItems.length - 1;
  document.querySelector("#result-done").textContent = more ? `Далее (${resultIndex + 1}/${resultItems.length})` : "Готово";
  document.querySelector("#result-add").hidden = more;
}

document.querySelector("#result-done").addEventListener("click", () => {
  if (resultIndex < resultItems.length - 1) { resultIndex++; renderWorkoutResult(); }
  else resultDialog.close();
});
document.querySelector("#result-back").addEventListener("click", () => resultDialog.close());
document.querySelector("#result-add").addEventListener("click", () => {
  resultDialog.close();
  if (!resultFromCatalog) document.querySelector("#back-categories").click();
  switchTab("exercises");
  window.scrollTo({ top: 0, behavior: "smooth" });
});

async function initialize() {
  renderCategories();
  const date = new Date();
  planTargetDay = (date.getDay() + 6) % 7;
  await loadProfile();
  await loadReminderSettings();
  await loadServerTimer();
  try { await loadExerciseCatalog(); } catch (error) { showError(error); }
}

initialize();
