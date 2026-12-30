"use strict";

const $ = (id) => document.getElementById(id);

const STRINGS = {
  en: {
    names: { backend: "backren", frontend: "frontren", reviewer: "checkren", ideator: "idearen", user: "You", office: "Office" },
    roles: { backend: "Backend developer", frontend: "Frontend developer", reviewer: "Reviewer", ideator: "Idea maker" },
    looks: {
      title: "Meet your team",
      intro: "Pick how each of them looks. You can change it later from any agent's card.",
      style: "Hair", hair: "Hair color", skin: "Skin",
      shuffle: "Shuffle", done: "Done", close: "Close",
      styles: { headphones: "Headphones", tuft: "Tuft", buns: "Buns", beanie: "Beanie", short: "Short", long: "Long" },
      hairs: {
        black: "Black", brown: "Brown", auburn: "Auburn", ginger: "Ginger",
        blonde: "Blonde", teal: "Teal", pink: "Pink", silver: "Silver",
      },
      skins: { light: "Light", fair: "Fair", medium: "Medium", tan: "Tan", deep: "Deep" },
    },
    room: {
      title: "Decorate the office",
      intro: "Make the room yours. The agents don't mind.",
      wall: "Walls", floor: "Floor", art: "Picture", extras: "Extras",
      walls: { sky: "Sky", mint: "Mint", peach: "Peach", lavender: "Lavender", cream: "Cream", night: "Night" },
      floors: { oak: "Oak", walnut: "Walnut", tiles: "Tiles", carpet: "Carpet" },
      arts: { landscape: "Landscape", abstract: "Abstract", moon: "Moon" },
      extra_names: { plant: "Plant", rug: "Rug", cat: "Office cat" },
    },
    status: {
      idle: "resting", working: "working", reviewing: "reviewing", approved: "approved", rejected: "has notes",
      thinking: "thinking", ready: "ideas ready", sleeping: "sleeping", asking: "asks you",
    },
    static: {
      connecting: "connecting…",
      cost_title: "Cost estimated by Claude Code; with a subscription it uses your limits, not money",
      limits_label: "Subscription limits",
      scene_label: "Pixel office: backren and checkren at the back, frontren and idearen in front. Click an agent to see its skills.",
      topic_label: "TOPIC FOR IDEAREN",
      topic_placeholder: "For example: tools for students before exams",
      btn_ideas: "Get ideas",
      style_label: "STYLE FROM FRONTREN",
      style_placeholder: "The product and who it is for, or leave empty",
      btn_styles: "Show styles",
      style_files_hint: "screenshots you like: Pinterest, Dribbble, anything",
      open_drawer: "Open skills and activity",
      task_label: "TASK FOR",
      dev_label: "Who gets the task",
      dev_backend_title: "backren: data, APIs, logic",
      dev_frontend_title: "frontren: pages, components, style",
      btn_task: "Give task",
      btn_queue: "To the queue",
      btn_queue_title: "It starts by itself when the work before it is accepted",
      queue_title: "NEXT IN THE QUEUE",
      btn_queue_start: "Start next",
      answer_placeholder: "Or answer in your own words",
      btn_answer: "Answer",
      btn_decide: "You decide",
      btn_attach: "📎 Attach files",
      btn_projects: "◂ Projects",
      projects_heading: "PROJECTS",
      new_project_label: "New project",
      new_project_placeholder: "For example: hackathon-timer",
      btn_create: "Create",
      projects_empty: "No projects yet. Create the first one above.",
      open_folder_label: "Open a folder from elsewhere",
      open_folder_placeholder: "For example: C:\\Users\\you\\Desktop\\my-app",
      btn_open: "Open",
      files_hint: "or drop them here, or paste a screenshot",
      btn_review: "Call checkren",
      btn_rework: "Send back",
      btn_accept: "Accept",
      btn_changes: "What changed",
      btn_throw: "Throw away",
      btn_keep: "Keep it",
      btn_bring_back: "Bring it back",
      unfinished: "The work was interrupted, so it is not finished yet.",
      btn_go_on: "Continue",
      btn_undo: "Undo this task",
      history_title: "ACCEPTED TASKS",
      history_hint: "Open one to see what it changed, or to undo it.",
      bell: "Notifications and sounds: the office calls you when work is ready, has problems or needs your answer",
      btn_stop: "Stop",
      autopilot_label: "AUTOPILOT",
      rounds_label: "Max rounds",
      checks_title: "THIS PROJECT'S CHECKS",
      checks_text: "This project runs these commands on your computer before every review. They come from its .ai-review.toml, and the office's agents didn't write them. Run them only if you trust where the project came from.",
      checks_allow: "Run them",
      checks_refuse: "Don't run",
      change_look: "Change look",
      decorate: "Decorate the office",
      preview_title: "PREVIEW",
      preview_open: "Open ↗",
      preview_refresh: "Look again",
      log_title: "LOG",
      log_empty: "All quiet. Give backren or frontren a task.",
      now_title: "NOW",
      model_title: "MODEL AND EFFORT",
      model_label: "Model",
      effort_label: "Effort",
      choice_note: "Applies from the agent's next run and stays after a restart.",
      skills_title: "SKILLS",
      activity_title: "ACTIVITY",
      close: "Close",
      time_label: "Time of day in the office",
      time_auto: "AUTO",
      time_day: "DAY",
      time_night: "NIGHT",
      time_auto_title: "Follow your clock",
    },
    online: "online",
    offline: "offline",
    older_office: "This office was opened before the update, so it is still the old version. When the agents are done, close its terminal window and start Rens Office again.",
    claude_missing: "Claude Code isn't installed, so the agents can't work yet. Install it from code.claude.com, sign in with `claude auth login`, then reload this page.",
    claude_signed_out: "Nobody is signed in to Claude Code on this computer. Start the office again and sign in with your own Claude account when the browser opens. Or run `claude auth login` in a terminal and reload this page.",
    task_placeholder: {
      backend: "For example: an API that keeps notes in SQLite, with tests",
      frontend: "For example: a landing page for the timer, phone first",
    },
    hint_working: (name) => `${name} is working. The next task can go to the queue meanwhile.`,
    hint_asking: (name) => `${name} is waiting for your answer: the question is right under the office.`,
    hint_reviewing: "checkren is checking the changes…",
    hint_sent: "The fixes are ready. Call checkren to check them.",
    hint_rework: "There are review notes: send the work back or adjust the task.",
    hint_approved_notes: "Approved with minor notes. Accept it or send it back.",
    hint_approved: "Approved. Press “Accept” to commit the work to git.",
    hint_approved_next: "Approved. Press “Accept” to commit the work, and the next task in the queue starts.",
    hint_started: "The work is ready. See what changed, call checkren, or accept it as is.",
    thrown: (title) => `“${title}” was thrown away, and the files are as they were before it.`,
    asks: (name) => `${name} asks`,
    queue: {
      up: (title) => `Move up: ${title}`,
      remove: (title) => `Take out of the queue: ${title}`,
      paused: "These tasks wait for your word.",
      manual: "The next one starts when you accept the task before it. With the autopilot on, the office goes through the list by itself and accepts what checkren approves.",
      pilot: "The office goes through the list by itself: it accepts what checkren approves, and the last task waits for you. Each one is a commit of its own, so any of them can be undone later.",
    },
    undone: "undone",
    bell: {
      blocked: "The browser blocks this page's notifications, so there will only be sounds. You can allow them next to the page's address.",
      sounds_only: "This browser can't show notifications from the office, so there will only be sounds.",
    },
    changes: {
      title: "What changed",
      loading: "Looking at the files…",
      none: "No file has changed since the task began.",
      summary: (n, added, removed) => `${n} ${n === 1 ? "file" : "files"} since the task began: ${added} ${added === 1 ? "line" : "lines"} added, ${removed} removed`,
      status: { added: "new", deleted: "deleted", changed: "changed", renamed: "renamed" },
      from: (path) => `was ${path}`,
      binary: "Not a text file, so there are no lines to show.",
      same: "No line changed.",
      more: (n) => `${n} more ${n === 1 ? "line" : "lines"} not shown`,
      sure: "Put every file back to how it was before the task? You can bring the work back until you give the next one.",
      past_summary: (n, added, removed) => `This task changed ${n} ${n === 1 ? "file" : "files"}: ${added} ${added === 1 ? "line" : "lines"} added, ${removed} removed`,
      past_none: "This task changed no files.",
      undo: "Undoing takes only this task's changes out of the project, and you can bring them back.",
      undone: "This task is undone: its changes are not in the project now.",
      wait_busy: "You can undo it when the agents finish.",
      wait_task: "To undo it, accept the work in progress or throw it away first.",
    },
    pilot: {
      off: "Work → review → fixes on its own, until approved or the round limit",
      running: (r, max) => (r ? `Round ${r} of ${max}` : "Running"),
      asking: "Waiting for your answer",
      approved: "Done: approved",
      limit: "Stopped: round limit reached",
      error: "Stopped: an error",
      stopped: "Stopped",
    },
    verdict_sent: (name) => `Notes sent to ${name}`,
    verdict_approved: "Approved",
    verdict_rejected: "Needs work",
    check_failed: (cmd) => `check failed: ${cmd}`,
    serious: (n) => `${n} serious ${n === 1 ? "issue" : "issues"}`,
    non_blocking: (n) => `${n} ${n === 1 ? "note" : "notes"}, none blocking`,
    no_notes: "No notes",
    how_to_fix: "How to fix:",
    in_use: "in use",
    no_skills: "No skills (started with --no-skills)",
    no_activity: "Nothing yet",
    projects_in: (folder) => `Each project is a folder in ${folder}`,
    open_project: "Open",
    project_now: (title) => `now: ${title}`,
    project_last: (title) => `last done: ${title}`,
    project_fresh: "nothing done yet",
    project_done: (n) => `tasks done: ${n}`,
    error_status: (code) => `Error ${code}`,
    no_connection: "Cannot reach the server",
    empty_task: "Write what needs to be done",
    empty_topic: "Write a topic for the ideas",
    ideas_for: (topic) => `Ideas on “${topic}”`,
    recommended: "recommended",
    scope: { small: "small", medium: "medium", large: "large" },
    brief: (name) => `Brief for ${name}`,
    interface: "Interface:",
    hand_off: (name) => `Give to ${name}`,
    hand_other: (name) => `or to ${name}`,
    handed: (name) => `With ${name}`,
    to_queue: "To the queue",
    queued: "In the queue",
    preview_looking: "Opening the page in a browser…",
    preview_seen: (page, when) => `${page}, as the office saw it at ${when}`,
    preview_no_browser: "No Chrome or Edge found on this computer, so there is nothing to show the page in.",
    preview_failed: (error) => `Could not open the page: ${error}`,
    preview_faint: "Hard to read, check by eye:",
    shot_alt: { desktop: "The page on a desktop", phone: "The page on a phone" },
    fonts: (heading, body) => `${heading} · ${body}`,
    preview_button: "Start",
    style_more: "Shapes, components, references",
    style_shapes: "Shapes:",
    style_components: "Components:",
    style_fits: "Why it fits:",
    choose_style: "Choose",
    chosen_style: "✓ In DESIGN.md",
    limits: { five_hour: "5h", seven_day: "week", seven_day_opus: "week · Opus", seven_day_sonnet: "week · Sonnet" },
    limits_none: "limits —",
    limits_checking: "limits…",
    limits_none_title: "Click to check your subscription limits: one tiny request to Haiku",
    limit_title: (name, pct, when) => `${name}: ${pct}% used, resets ${when}. Click to check again.`,
    models: {
      haiku: "Haiku · fast and cheap",
      sonnet: "Sonnet · balanced",
      opus: "Opus · strong",
      fable: "Fable · strongest, may need usage credits",
    },
    auto_from: (value) => `auto (${value})`,
    auto_claude_code: "auto (Claude Code's default)",
    auto_review_effort: "auto (the project's, else high)",
    remove_file: (name) => `Remove ${name}`,
    file_too_big: (name) => `${name} is larger than 20 MB`,
  },
  ru: {
    names: { backend: "backren", frontend: "frontren", reviewer: "checkren", ideator: "idearen", user: "Ты", office: "Офис" },
    roles: { backend: "Бэкенд-разработчик", frontend: "Фронтенд-разработчик", reviewer: "Ревьюер", ideator: "Генератор идей" },
    looks: {
      title: "Знакомься с командой",
      intro: "Выбери, как выглядит каждый. Потом это можно поменять в карточке любого агента.",
      style: "Причёска", hair: "Цвет волос", skin: "Кожа",
      shuffle: "Случайно", done: "Готово", close: "Закрыть",
      styles: { headphones: "Наушники", tuft: "Хохолок", buns: "Пучки", beanie: "Шапка", short: "Коротко", long: "Длинные" },
      hairs: {
        black: "Чёрные", brown: "Каштановые", auburn: "Медные", ginger: "Рыжие",
        blonde: "Светлые", teal: "Бирюзовые", pink: "Розовые", silver: "Седые",
      },
      skins: { light: "Очень светлая", fair: "Светлая", medium: "Средняя", tan: "Смуглая", deep: "Тёмная" },
    },
    room: {
      title: "Обустрой офис",
      intro: "Сделай комнату своей. Агенты не против.",
      wall: "Стены", floor: "Пол", art: "Картина", extras: "Детали",
      walls: { sky: "Небо", mint: "Мята", peach: "Персик", lavender: "Лаванда", cream: "Крем", night: "Ночь" },
      floors: { oak: "Дуб", walnut: "Орех", tiles: "Плитка", carpet: "Ковролин" },
      arts: { landscape: "Пейзаж", abstract: "Абстракция", moon: "Луна" },
      extra_names: { plant: "Растение", rug: "Ковёр", cat: "Офисный кот" },
    },
    // Present tense and impersonal forms, so no status guesses anyone's gender.
    status: {
      idle: "отдыхает", working: "работает", reviewing: "проверяет", approved: "одобрено", rejected: "есть замечания",
      thinking: "думает", ready: "идеи готовы", sleeping: "спит", asking: "спрашивает",
    },
    static: {
      connecting: "подключаюсь…",
      cost_title: "Стоимость по оценке Claude Code; с подпиской списываются лимиты, а не деньги",
      limits_label: "Лимиты подписки",
      scene_label: "Пиксельный офис: сзади backren и checkren, спереди frontren и idearen. Нажми на агента, чтобы увидеть его навыки.",
      topic_label: "ТЕМА ДЛЯ IDEAREN",
      topic_placeholder: "Например: инструменты для студентов перед сессией",
      btn_ideas: "Придумать идеи",
      style_label: "СТИЛЬ ОТ FRONTREN",
      style_placeholder: "Что это и для кого, или оставь пустым",
      btn_styles: "Показать стили",
      style_files_hint: "скриншоты, которые нравятся: Pinterest, Dribbble, что угодно",
      open_drawer: "Открыть навыки и действия",
      task_label: "ЗАДАЧА ДЛЯ",
      dev_label: "Кому задача",
      dev_backend_title: "backren: данные, API, логика",
      dev_frontend_title: "frontren: страницы, компоненты, стиль",
      btn_task: "Дать задачу",
      btn_queue: "В очередь",
      btn_queue_title: "Начнётся сама, когда работа перед ней будет принята",
      queue_title: "ДАЛЬШЕ В ОЧЕРЕДИ",
      btn_queue_start: "Начать следующую",
      answer_placeholder: "Или ответь своими словами",
      btn_answer: "Ответить",
      btn_decide: "На твоё усмотрение",
      btn_attach: "📎 Прикрепить файлы",
      btn_projects: "◂ Проекты",
      projects_heading: "ПРОЕКТЫ",
      new_project_label: "Новый проект",
      new_project_placeholder: "Например: таймер-для-хакатона",
      btn_create: "Создать",
      projects_empty: "Проектов пока нет. Создай первый выше.",
      open_folder_label: "Открыть папку из другого места",
      open_folder_placeholder: "Например: C:\\Users\\you\\Desktop\\my-app",
      btn_open: "Открыть",
      files_hint: "или перетащи их сюда, или вставь скриншот",
      btn_review: "Позвать checkren",
      btn_rework: "На доработку",
      btn_accept: "Принять",
      btn_changes: "Что изменилось",
      btn_throw: "Выбросить",
      btn_keep: "Оставить",
      btn_bring_back: "Вернуть",
      unfinished: "Работу прервали, и она ещё не закончена.",
      btn_go_on: "Продолжить",
      btn_undo: "Отменить эту задачу",
      history_title: "ПРИНЯТЫЕ ЗАДАЧИ",
      history_hint: "Открой задачу, чтобы увидеть её изменения или отменить её.",
      bell: "Уведомления и звуки: офис позовёт, когда работа готова, есть проблемы или нужен твой ответ",
      btn_stop: "Стоп",
      autopilot_label: "АВТОПИЛОТ",
      rounds_label: "Раундов, не больше",
      checks_title: "ПРОВЕРКИ ПРОЕКТА",
      checks_text: "Перед каждым ревью этот проект запускает на твоём компьютере эти команды. Они из его .ai-review.toml, и писали их не агенты офиса. Разрешай, только если доверяешь, откуда этот проект.",
      checks_allow: "Запускать",
      checks_refuse: "Не запускать",
      change_look: "Сменить облик",
      decorate: "Обустроить офис",
      preview_title: "ПРЕВЬЮ",
      preview_open: "Открыть ↗",
      preview_refresh: "Посмотреть снова",
      log_title: "ЖУРНАЛ",
      log_empty: "Пока тихо. Дай задачу backren или frontren.",
      now_title: "СЕЙЧАС",
      model_title: "МОДЕЛЬ И EFFORT",
      model_label: "Модель",
      effort_label: "Effort",
      choice_note: "Действует со следующего запуска агента и сохраняется после перезапуска.",
      skills_title: "НАВЫКИ",
      activity_title: "ДЕЙСТВИЯ",
      close: "Закрыть",
      time_label: "Время суток в офисе",
      time_auto: "АВТО",
      time_day: "ДЕНЬ",
      time_night: "НОЧЬ",
      time_auto_title: "По твоим часам",
    },
    online: "на связи",
    offline: "нет связи",
    older_office: "Этот офис открыт ещё до обновления, поэтому он старой версии. Когда агенты закончат, закрой его окно терминала и запусти Rens Office снова.",
    claude_missing: "Claude Code не установлен, поэтому агенты пока не могут работать. Установи его с code.claude.com, войди командой `claude auth login` и обнови страницу.",
    claude_signed_out: "На этом компьютере никто не вошёл в Claude Code. Запусти офис заново и войди в свой аккаунт Claude, когда откроется браузер. Или выполни в терминале `claude auth login` и обнови страницу.",
    task_placeholder: {
      backend: "Например: API для заметок с хранением в SQLite и тестами",
      frontend: "Например: лендинг для таймера, сначала под телефон",
    },
    hint_working: (name) => `${name} работает. Следующую задачу пока можно поставить в очередь.`,
    hint_asking: (name) => `${name} ждёт твоего ответа: вопрос прямо под офисом.`,
    hint_reviewing: "checkren проверяет изменения…",
    hint_sent: "Исправления готовы. Позови checkren, чтобы проверить их.",
    hint_rework: "Есть замечания: отправь на доработку или поправь задачу.",
    hint_approved_notes: "Работа одобрена, но есть мелкие замечания. Можно принять или отправить на доработку.",
    hint_approved: "Работа одобрена. Нажми «Принять», чтобы зафиксировать её в git.",
    hint_approved_next: "Работа одобрена. Нажми «Принять», и начнётся следующая задача из очереди.",
    hint_started: "Работа готова. Посмотри, что изменилось, позови checkren или прими как есть.",
    thrown: (title) => `«${title}» — работа выброшена, файлы снова такие, как до неё.`,
    asks: (name) => `${name} спрашивает`,
    queue: {
      up: (title) => `Поднять выше: ${title}`,
      remove: (title) => `Убрать из очереди: ${title}`,
      paused: "Эти задачи ждут твоей команды.",
      manual: "Следующая начнётся, когда примешь задачу перед ней. С автопилотом офис идёт по списку сам и принимает всё, что checkren одобряет.",
      pilot: "Офис идёт по списку сам: принимает всё, что checkren одобряет, а последняя задача ждёт тебя. У каждой свой коммит, поэтому любую можно потом отменить.",
    },
    undone: "отменена",
    bell: {
      blocked: "Браузер не разрешает этой странице уведомления, поэтому будут только звуки. Разрешить можно рядом с адресом страницы.",
      sounds_only: "Этот браузер не показывает уведомления офиса, поэтому будут только звуки.",
    },
    changes: {
      title: "Что изменилось",
      loading: "Смотрю файлы…",
      none: "С начала задачи ни один файл не изменился.",
      summary: (n, added, removed) => `${n} ${plural(n, "файл", "файла", "файлов")} с начала задачи: строк добавлено ${added}, убрано ${removed}`,
      status: { added: "новый", deleted: "удалён", changed: "изменён", renamed: "переименован" },
      from: (path) => `был ${path}`,
      binary: "Это не текстовый файл, строк в нём нет.",
      same: "Ни одна строка не изменилась.",
      more: (n) => `Ещё ${n} ${plural(n, "строка", "строки", "строк")} не ${plural(n, "показана", "показаны", "показано")}`,
      sure: "Вернуть все файлы к тому, какими они были до задачи? Работу можно будет вернуть, пока не дашь следующую.",
      past_summary: (n, added, removed) => `Эта задача изменила ${n} ${plural(n, "файл", "файла", "файлов")}: строк добавлено ${added}, убрано ${removed}`,
      past_none: "Эта задача не изменила ни одного файла.",
      undo: "Отмена убирает из проекта изменения только этой задачи, и их можно вернуть.",
      undone: "Эта задача отменена: её изменений сейчас нет в проекте.",
      wait_busy: "Отменить можно будет, когда агенты закончат.",
      wait_task: "Чтобы отменить её, сначала прими текущую работу или выбрось её.",
    },
    pilot: {
      off: "Работа → ревью → доработка сами, пока не одобрят или не кончатся раунды",
      running: (r, max) => (r ? `Раунд ${r} из ${max}` : "Работает"),
      asking: "Ждёт твоего ответа",
      approved: "Готово: одобрено",
      limit: "Стоп: лимит раундов",
      error: "Стоп: ошибка",
      stopped: "Остановлено",
    },
    verdict_sent: (name) => `Замечания отправлены ${name}`,
    verdict_approved: "Одобрено",
    verdict_rejected: "Нужна доработка",
    check_failed: (cmd) => `упала проверка ${cmd}`,
    serious: (n) => `${n} ${plural(n, "серьёзное замечание", "серьёзных замечания", "серьёзных замечаний")}`,
    non_blocking: (n) => `${n} ${plural(n, "замечание", "замечания", "замечаний")}, ни одного блокирующего`,
    no_notes: "Замечаний нет",
    how_to_fix: "Как исправить:",
    in_use: "сейчас",
    no_skills: "Навыков нет (запущено с --no-skills)",
    no_activity: "Пока ничего",
    projects_in: (folder) => `Каждый проект — папка в ${folder}`,
    open_project: "Открыть",
    project_now: (title) => `сейчас: ${title}`,
    project_last: (title) => `последнее: ${title}`,
    project_fresh: "пока ничего не сделано",
    project_done: (n) => `принято задач: ${n}`,
    error_status: (code) => `Ошибка ${code}`,
    no_connection: "Нет связи с сервером",
    empty_task: "Напиши, что нужно сделать",
    empty_topic: "Напиши тему для идей",
    ideas_for: (topic) => `Идеи по теме «${topic}»`,
    recommended: "рекомендую",
    scope: { small: "небольшая", medium: "средняя", large: "большая" },
    brief: (name) => `ТЗ для ${name}`,
    interface: "Интерфейс:",
    hand_off: (name) => `Передать ${name}`,
    hand_other: (name) => `или ${name}`,
    handed: (name) => `У ${name}`,
    to_queue: "В очередь",
    queued: "В очереди",
    preview_looking: "Открываю страницу в браузере…",
    preview_seen: (page, when) => `${page} — как её увидел офис в ${when}`,
    preview_no_browser: "На этом компьютере не нашлось Chrome или Edge, поэтому показать страницу не в чем.",
    preview_failed: (error) => `Не удалось открыть страницу: ${error}`,
    preview_faint: "Плохо читается, проверь глазами:",
    shot_alt: { desktop: "Страница на компьютере", phone: "Страница на телефоне" },
    fonts: (heading, body) => `${heading} · ${body}`,
    preview_button: "Начать",
    style_more: "Формы, компоненты, референсы",
    style_shapes: "Формы:",
    style_components: "Компоненты:",
    style_fits: "Почему подходит:",
    choose_style: "Выбрать",
    chosen_style: "✓ В DESIGN.md",
    limits: { five_hour: "5 ч", seven_day: "неделя", seven_day_opus: "неделя · Opus", seven_day_sonnet: "неделя · Sonnet" },
    limits_none: "лимиты —",
    limits_checking: "лимиты…",
    limits_none_title: "Нажми, чтобы проверить лимиты подписки: один крошечный запрос к Haiku",
    limit_title: (name, pct, when) => `${name}: использовано ${pct}%, сброс ${when}. Нажми, чтобы проверить снова.`,
    models: {
      haiku: "Haiku · быстрая и дешёвая",
      sonnet: "Sonnet · золотая середина",
      opus: "Opus · сильная",
      fable: "Fable · самая сильная, может требовать кредиты",
    },
    auto_from: (value) => `авто (${value})`,
    auto_claude_code: "авто (как в Claude Code)",
    auto_review_effort: "авто (из проекта или high)",
    remove_file: (name) => `Убрать ${name}`,
    file_too_big: (name) => `${name} больше 20 МБ`,
  },
};

const LOG_KEEP = 500;
const AGENTS = ["backend", "frontend", "reviewer", "ideator"];
const DEVELOPERS = ["backend", "frontend"];
const DEVELOPER_KEY = "rens-office-developer";
const BELL_KEY = "rens-office-bell";

let state = null;
let newest = 0; // the number of the newest state shown (`order` in core.py)
let lang = "en";
const log = []; // every entry the server sent, for the drawer's per-agent activity
let drawerAgent = null;
let drawerOpener = null;
let taskDeveloper = "backend"; // who the next task goes to
let claudeStatus = null; // whether Claude Code is installed and signed in, asked once at load
const newer = new URLSearchParams(location.search).get("newer"); // the version installed since this office was opened
let version = null; // of the office this page is connected to
const S = () => STRINGS[lang];

function plural(n, one, few, many) {
  const mod10 = n % 10, mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

function formatCost(usd) {
  if (!usd) return "";
  return usd < 0.01 ? "< $0.01" : `≈ $${usd.toFixed(2)}`;
}

// ---------- language ----------

function applyLanguage(next) {
  lang = next;
  document.documentElement.lang = lang;
  const s = S().static;
  document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = s[el.dataset.i18n]));
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => (el.placeholder = s[el.dataset.i18nPlaceholder]));
  document.querySelectorAll("[data-i18n-title]").forEach((el) => (el.title = s[el.dataset.i18nTitle]));
  document.querySelectorAll("[data-i18n-label]").forEach((el) => el.setAttribute("aria-label", s[el.dataset.i18nLabel]));
  document.querySelectorAll(".lang-switch button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  $("task-input").placeholder = S().task_placeholder[taskDeveloper];
  const conn = $("conn");
  if (conn.dataset.state === "online") conn.textContent = S().online;
  else if (conn.dataset.state === "offline") conn.textContent = S().offline;
  document.querySelectorAll(".feed .who").forEach(renderWho);
  if (drawerAgent) renderDrawerLog();
  renderAccountNote();
  if ($("looks-dialog").open) renderLooks();
  if ($("room-dialog").open) renderRoom();
  if ($("changes-dialog").open) renderChanges();
}

// A note at the top: this is the office from before an update, or the agents can't work, with no Claude
// Code or nobody signed in to it.
function renderAccountNote() {
  const note = $("account-note");
  let key = null;
  if (newer !== null) key = "older_office";
  else if (claudeStatus && !claudeStatus.installed) key = "claude_missing";
  else if (claudeStatus && claudeStatus.signed_in === false) key = "claude_signed_out";
  note.hidden = !key;
  if (key) richText(note, S()[key]);
}

async function checkClaude() {
  try {
    const response = await fetch("/api/claude");
    if (response.ok) claudeStatus = await response.json();
  } catch {
    // The office works without the note.
  }
  renderAccountNote();
}

// ---------- rendering ----------

// Agents write code between backticks and bold between double asterisks; show those, not the signs.
// Built from text nodes, never innerHTML, so nothing an agent writes can become markup.
function richText(el, text) {
  const parts = String(text ?? "").split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/);
  el.replaceChildren(...parts.map((part, i) => {
    if (i % 2 === 0) return document.createTextNode(part);
    const code = part.startsWith("`");
    const marked = document.createElement(code ? "code" : "strong");
    marked.textContent = code ? part.slice(1, -1) : part.slice(2, -2);
    return marked;
  }));
}

// An agent with nothing to do is resting, or asleep at night; the scene knows which.
function statusText(agent, status) {
  const t = S();
  if (status === "idle" && window.OfficeScene?.restOf(agent) === "sleep") return t.status.sleeping;
  return t.status[status] || status;
}

function renderPlates() {
  if (!state?.agents) return; // nothing has come yet, or it is the list of projects
  for (const agent of AGENTS) {
    if (state.agents[agent]) $(`status-${agent}`).textContent = statusText(agent, state.agents[agent].status);
  }
  if (drawerAgent) renderDrawer();
}

// A bubble shows the start of what the agent says; the log and its drawer have all of it.
function setBubble(agent, text) {
  const bubble = $(`bubble-${agent}`);
  const line = bubble.firstElementChild;
  if (line.textContent !== text) {
    line.textContent = text;
    bubble.classList.remove("pop");
    void bubble.offsetWidth; // restart the animation
    bubble.classList.add("pop");
  }
}

function render(s) {
  if (s !== state) {
    if (s.order < newest) return; // it was overtaken: the page already shows what came after it
    newest = s.order || 0; // the list of projects has none
  }
  // The office was started again and has this project closed: the page starts again too, like after
  // any other switch, instead of leaving this one's windows open over the list.
  if (state && state.project?.path !== s.project?.path) {
    reloadPage();
    return;
  }
  const opened = !state;
  state = s;
  if (s.lang && s.lang !== lang) applyLanguage(s.lang);
  renderLimits(s.limits, s.limits_checking);
  // Without an open project the page is the project list.
  const listing = !s.project;
  $("projects-view").hidden = !listing;
  $("office-view").hidden = listing;
  $("btn-projects").hidden = listing;
  // The list has no office to check the limits with; it shows them once a project has.
  $("limits").hidden = listing && !s.limits?.length;
  if (listing) {
    renderProjects(s);
    return;
  }
  if (opened) putBackTyped();
  const t = S();
  $("workspace").textContent = s.project.path;
  $("workspace").title = s.project.path;
  $("cost").textContent = formatCost(s.cost_usd);

  for (const agent of AGENTS) {
    const a = s.agents[agent];
    if (!a) continue;
    $(`desk-${agent}`).dataset.status = a.status;
    setBubble(agent, a.bubble.replace(/`|\*\*/g, ""));
    $(`status-${agent}`).textContent = statusText(agent, a.status);
  }

  const workingDev = DEVELOPERS.find((dev) => s.agents[dev]?.status === "working");
  const working = Boolean(workingDev);
  // A developer looking for a style takes no task until it is done.
  const looking = (dev) => s.agents[dev]?.status === "thinking";
  const reviewing = s.agents.reviewer.status === "reviewing";
  const busy = working || reviewing;
  const started = s.task !== null;
  const asking = Boolean(s.question);
  const fresh = Boolean(s.verdict && !s.verdict.sent);
  const needsRework = fresh && !s.verdict.approved;
  const hasIssues = fresh && s.verdict.issues.length > 0;

  $("btn-task").disabled = busy || looking(taskDeveloper);
  $("btn-review").disabled = busy || !started || asking;
  $("btn-rework").disabled = busy || looking(ownerOf(s)) || !(needsRework || hasIssues);
  $("btn-accept").disabled = busy || !started;
  $("btn-changes").disabled = !started;
  $("btn-stop").disabled = !busy;

  const unfinished = s.unfinished && !busy;
  let hint = "";
  if (working) hint = t.hint_working(t.names[workingDev]);
  else if (reviewing) hint = t.hint_reviewing;
  else if (asking) hint = t.hint_asking(t.names[s.question.agent]);
  else if (unfinished) hint = ""; // the line with Continue says it
  else if (s.verdict?.sent) hint = t.hint_sent;
  else if (needsRework) hint = t.hint_rework;
  else if (s.verdict?.approved && hasIssues) hint = t.hint_approved_notes;
  else if (s.verdict?.approved) hint = s.queue.length ? t.hint_approved_next : t.hint_approved;
  else if (started) hint = t.hint_started;
  $("hint").textContent = hint;
  $("hint").hidden = !hint && Boolean(s.thrown || unfinished);
  $("unfinished").hidden = !unfinished;

  $("thrown").hidden = !s.thrown || started;
  if (s.thrown) $("thrown-text").textContent = t.thrown(s.thrown.title);
  $("btn-bring-back").disabled = busy;
  stepChanges(busy, started);

  renderQuestion(s.question, busy || (asking && looking(s.question.agent)));
  renderQueue(s, busy);
  renderHistory(s.history);
  renderAutopilot(s.autopilot, asking);
  renderIdeas(s, busy);
  renderStyles(s, busy);
  renderChecks(s.pending_checks);
  renderPreview(s.preview);
  renderVerdict(s.verdict, ownerOf(s));
  if (drawerAgent) renderDrawer();
  window.OfficeScene?.setState(s);
}

// The subscription's usage, as Claude Code reports it: a small bar per limit window.
function renderLimits(limits, checking) {
  const t = S();
  const box = $("limits");
  box.setAttribute("aria-busy", String(Boolean(checking)));
  if (!limits?.length) {
    box.textContent = checking ? t.limits_checking : t.limits_none;
    box.title = t.limits_none_title;
    return;
  }
  box.title = "";
  box.replaceChildren(...limits.map((w) => {
    const pct = Math.round(w.used * 100);
    const name = t.limits[w.name] || w.name;
    const item = document.createElement("span");
    item.className = "limit";
    item.dataset.level = w.status === "rejected" || pct >= 90 ? "high" : w.status === "allowed_warning" || pct >= 70 ? "warn" : "ok";
    const when = w.resets_at
      ? new Date(w.resets_at * 1000).toLocaleString(lang, { weekday: "short", hour: "2-digit", minute: "2-digit" })
      : "—";
    item.title = t.limit_title(name, pct, when);
    const label = document.createElement("span");
    label.textContent = name;
    const bar = document.createElement("span");
    bar.className = "bar";
    const fill = document.createElement("span");
    fill.style.width = `${Math.min(100, Math.max(0, pct))}%`;
    bar.append(fill);
    const value = document.createElement("span");
    value.textContent = `${pct}%`;
    item.append(label, bar, value);
    return item;
  }));
}

function renderProjects(s) {
  const t = S();
  $("workspace").textContent = s.projects_dir;
  $("workspace").title = s.projects_dir;
  $("projects-dir").textContent = t.projects_in(s.projects_dir);
  $("projects-empty").hidden = s.projects.length > 0;
  $("project-list").replaceChildren(...s.projects.map((project) => {
    const li = document.createElement("li");
    li.className = "project-item";
    const about = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = project.name;
    const info = document.createElement("span");
    info.className = "project-info";
    const where = project.task ? t.project_now(project.task)
      : project.last_done ? t.project_last(project.last_done) : t.project_fresh;
    const when = new Date(project.updated * 1000).toLocaleString(lang, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    info.textContent = [where, t.project_done(project.done), when].join(" · ");
    about.append(name, info);
    const open = document.createElement("button");
    open.type = "button";
    open.className = "btn primary";
    open.textContent = t.open_project;
    open.addEventListener("click", () => projectAction("/api/projects/open", { path: project.path }));
    li.append(about, open);
    return li;
  }));
}

// Opening, creating or leaving a project changes the whole page, so it loads again: once, though
// both the answer and the server's event about the switch ask for it.
let reloading = false;

function reloadPage() {
  if (reloading) return;
  reloading = true;
  location.reload();
}

async function projectAction(path, body = {}) {
  if (await post(path, body)) reloadPage();
}

function renderAutopilot(pilot, asking) {
  if (!pilot) return;
  const t = S().pilot;
  const box = $("autopilot");
  const stateName = !pilot.enabled ? "off" : pilot.halted || "running";
  box.dataset.state = stateName;
  $("autopilot-toggle").checked = pilot.enabled;
  $("autopilot-rounds").value = String(pilot.max_rounds);
  $("autopilot-status").textContent = stateName !== "running" ? t[stateName]
    : asking ? t.asking : t.running(pilot.round, pilot.max_rounds);
}

// ---------- a developer's question ----------

let questionKey = "";

// The question a developer stopped to ask, the answers it offers, and room for another one.
function renderQuestion(question, busy) {
  const box = $("question");
  box.hidden = !question;
  // Rebuilt only for another question, so an answer being typed stays.
  const key = question ? JSON.stringify([lang, question]) : "";
  if (key !== questionKey) {
    if (JSON.parse(questionKey || "[]")[1]?.id !== question?.id) $("question-input").value = "";
    questionKey = key;
    if (question) buildQuestion(question);
  }
  box.querySelectorAll("button").forEach((button) => (button.disabled = busy));
}

function buildQuestion(question) {
  const t = S();
  $("question").dataset.agent = question.agent;
  $("question-title").textContent = t.asks(t.names[question.agent]);
  richText($("question-text"), question.text);
  window.OfficeScene?.drawPortrait($("question-portrait"), question.agent);
  $("question-options").replaceChildren(...question.options.map((option) => {
    const li = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "option";
    const label = document.createElement("strong");
    richText(label, option.label);
    button.append(label);
    if (option.about) {
      const about = document.createElement("span");
      richText(about, option.about);
      button.append(about);
    }
    button.addEventListener("click", () => sendAnswer(option.about ? `${option.label}: ${option.about}` : option.label));
    li.append(button);
    return li;
  }));
}

function sendAnswer(text) {
  return post("/api/answer", { id: state.question?.id, text });
}

// ---------- the queue ----------

let queueKey = "";

function renderQueue(s, busy) {
  const t = S().queue;
  const waiting = s.queue.length > 0;
  $("queue").hidden = !waiting;
  // It waits for the user's word when a project opens with tasks in it, or after work was thrown away.
  const paused = !s.queue_on && s.task === null && !busy;
  $("btn-queue-start").hidden = !paused;
  $("queue-note").textContent = paused ? t.paused : s.autopilot.enabled ? t.pilot : t.manual;

  const key = JSON.stringify([lang, s.queue]);
  if (key === queueKey) return;
  queueKey = key;
  const list = $("queue-list");
  // The list is built anew, so the button in use gets the focus back, or its neighbor if its task left.
  const { task, action } = list.contains(document.activeElement) ? document.activeElement.dataset : {};
  const place = [...list.children].findIndex((li) => li.dataset.task === task);
  list.replaceChildren(...s.queue.map((item, index) => queueItem(item, index)));
  if (!task) return;
  const row = [...list.children].find((li) => li.dataset.task === task) || list.children[Math.min(place, s.queue.length - 1)];
  const buttons = row ? [...row.querySelectorAll("button:not([hidden])")] : [];
  (buttons.find((button) => button.dataset.action === action) || buttons[0] || $("task-input")).focus();
}

function queueItem(item, index) {
  const t = S();
  const li = document.createElement("li");
  li.dataset.task = item.id;
  const who = document.createElement("span");
  who.className = "dev-tag";
  who.dataset.developer = item.developer;
  who.textContent = t.names[item.developer];
  const title = document.createElement("span");
  title.className = "queue-task";
  title.textContent = item.title;
  title.title = item.text;
  const button = (action, sign, label) => {
    const el = document.createElement("button");
    el.type = "button";
    el.className = "queue-button";
    el.dataset.task = item.id;
    el.dataset.action = action;
    el.textContent = sign;
    el.title = label;
    el.setAttribute("aria-label", label);
    el.addEventListener("click", (e) => {
      if (action === "remove" && crossedTwice(e)) return;
      post(`/api/queue/${action}`, { id: item.id });
    });
    return el;
  };
  const up = button("up", "↑", t.queue.up(item.title));
  up.hidden = index === 0;
  li.append(who, title, up, button("remove", "✕", t.queue.remove(item.title)));
  return li;
}

// ---------- the accepted tasks ----------

let historyKey = "";

function renderHistory(history) {
  $("history").hidden = !history.length;
  const key = JSON.stringify([lang, history]);
  if (key === historyKey) return;
  historyKey = key;
  const t = S();
  $("history-list").replaceChildren(...[...history].reverse().map((done) => {
    const li = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "past";
    button.dataset.undone = String(Boolean(done.undone));
    const title = document.createElement("strong");
    title.textContent = done.title;
    const info = document.createElement("span");
    const when = new Date(done.time * 1000).toLocaleString(lang, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    info.textContent = [t.names[done.by], when, done.undone && t.undone].filter(Boolean).join(" · ");
    button.append(title, info);
    button.addEventListener("click", () => openChanges(done.commit));
    li.append(button);
    return li;
  }));
}

let ideasKey = "";

function renderIdeas(s, busy) {
  const t = S();
  const thinking = s.agents.ideator?.status === "thinking";
  $("btn-ideas").disabled = thinking;
  $("btn-ideas-stop").disabled = !thinking;
  $("ideas-topic").textContent = s.ideas && s.topic ? t.ideas_for(s.topic) : "";

  const list = $("idea-cards");
  // Rebuild only when the ideas change, so open briefs stay open between updates.
  const waiting = s.queue.map((item) => item.idea).filter(Boolean);
  const key = JSON.stringify([lang, s.ideas, waiting]);
  if (key !== ideasKey) {
    const titles = (ideas) => (ideas || []).map((i) => i.title).join("\n");
    const sameIdeas = ideasKey && titles(JSON.parse(ideasKey)[1]) === titles(s.ideas);
    const open = sameIdeas ? [...list.querySelectorAll("details")].map((d) => d.open) : [];
    ideasKey = key;
    list.replaceChildren(...(s.ideas || []).map((idea, index) => ideaCard(idea, index, t, waiting.includes(idea.title))));
    // A handed-off idea changes the list, but the briefs someone opened stay open.
    list.querySelectorAll("details").forEach((d, i) => (d.open = Boolean(open[i])));
  }
  list.querySelectorAll(".idea-handoff").forEach((button) => {
    const idea = s.ideas[Number(button.dataset.index)];
    const later = button.dataset.later === "true";
    button.disabled = idea.handed || (!later && (busy || s.agents[button.dataset.developer]?.status === "thinking"));
    if (later) button.hidden = !busy && s.task === null && !s.queue.length; // with nothing to wait for, it can just start
  });
}

// ---------- what the agents changed ----------

let changes = null; // the files as the server last listed them; null while they load
let changesOf = null; // the commit of the accepted task on show; null for the work in progress
let changesAfter = 0; // how many tasks were accepted before the work in progress on show
let changesBusy = false;

async function openChanges(commit = null) {
  changesOf = commit;
  changesAfter = state.history.length;
  askToThrow(false);
  $("changes-dialog").showModal();
  await loadChanges();
}

async function loadChanges() {
  const asked = changesOf;
  changes = null;
  renderChanges();
  let files = null;
  let problem = "";
  try {
    const res = await fetch(asked ? `/api/changes?commit=${encodeURIComponent(asked)}` : "/api/changes");
    const data = await res.json();
    if (res.ok) files = data.files;
    else problem = data.error || S().error_status(res.status);
  } catch {
    problem = S().no_connection;
  }
  if (asked !== changesOf) return; // another task's window was opened meanwhile
  changes = files;
  if (changes) renderChanges();
  else $("changes-summary").textContent = problem;
}

// The open window keeps up with the office: read again when an agent finishes, closed once the
// work is accepted or thrown away. What an accepted task changed stays the same.
function stepChanges(busy, started) {
  const dialog = $("changes-dialog");
  const finished = changesBusy && !busy;
  changesBusy = busy;
  for (const id of ["changes-accept", "changes-throw", "changes-throw-yes"]) $(id).disabled = busy || !started;
  if (!dialog.open) return;
  if (changesOf) stepPast(busy, started);
  // A tab that was away can come back to the next task: its buttons must not act on that one.
  else if (!started || state.history.length !== changesAfter) dialog.close();
  else if (finished) loadChanges();
}

// Undoing the accepted task on show, or bringing it back, when the office has nothing in hand.
function stepPast(busy, started) {
  const t = S().changes;
  const undone = Boolean(state.history.find((done) => done.commit === changesOf)?.undone);
  $("changes-past-note").textContent = busy ? t.wait_busy : started ? t.wait_task : undone ? t.undone : t.undo;
  for (const [id, shown] of [["changes-undo", !undone], ["changes-redo", undone]]) {
    $(id).hidden = !shown;
    $(id).disabled = busy || started;
  }
}

function askToThrow(asking) {
  $("changes-past").hidden = !changesOf;
  $("changes-foot").hidden = asking || Boolean(changesOf);
  $("changes-sure").hidden = !asking;
  $("changes-question").textContent = S().changes.sure;
  if (asking) $("changes-keep").focus();
}

const OPEN_CHANGES_LINES = 120; // a change this small is shown whole at once

function renderChanges() {
  const t = S().changes;
  const total = (key) => changes.reduce((sum, file) => sum + file[key], 0);
  const [summary, none] = changesOf ? [t.past_summary, t.past_none] : [t.summary, t.none];
  $("changes-title").textContent = state.history.find((done) => done.commit === changesOf)?.title || t.title;
  $("changes-question").textContent = t.sure;
  if (changesOf) stepPast(changesBusy, state.task !== null);
  $("changes-summary").textContent = !changes ? t.loading
    : changes.length ? summary(changes.length, total("added"), total("removed")) : none;
  const small = changes && changes.reduce((sum, file) => sum + file.lines.length, 0) <= OPEN_CHANGES_LINES;
  $("changes-files").replaceChildren(...(changes || []).map((file) => changedFile(file, small || changes.length === 1)));
}

function changedFile(file, open) {
  const t = S().changes;
  const details = document.createElement("details");
  details.className = "change";
  details.dataset.status = file.status;
  const head = document.createElement("summary");
  const part = (className, text) => {
    const span = document.createElement("span");
    span.className = className;
    span.textContent = text;
    return span;
  };
  head.append(part("change-status", t.status[file.status]), part("change-path", file.path));
  if (file.from) head.append(part("change-from", t.from(file.from)));
  if (file.added) head.append(part("change-added", `+${file.added}`));
  if (file.removed) head.append(part("change-removed", `−${file.removed}`));
  details.append(head);
  // The lines are built when the file is opened, so a long list of files opens at once.
  details.addEventListener("toggle", () => {
    if (details.open && !details.querySelector(".change-body")) details.append(changeBody(file));
  });
  details.open = open;
  return details;
}

function changeBody(file) {
  const t = S().changes;
  const body = document.createElement("div");
  body.className = "change-body";
  if (!file.lines.length) {
    body.classList.add("change-note");
    body.textContent = file.binary ? t.binary : file.more ? t.more(file.more) : t.same;
    return body;
  }
  // A keyboard can scroll to the end of a long line. Text nodes only: the code is never markup.
  body.tabIndex = 0;
  const rows = document.createElement("div");
  rows.className = "change-rows";
  // The mark between two parts of a file says nothing at its very top.
  const [first] = file.lines;
  const lines = first[0] === "@" && first[2] <= 1 ? file.lines.slice(1) : file.lines;
  rows.append(...lines.map(([sign, before, after, text]) => {
    const row = document.createElement("div");
    row.className = "change-line";
    if (sign !== " ") row.dataset.sign = sign;
    const number = document.createElement("span");
    number.className = "change-number";
    number.textContent = sign === "@" ? "" : String(after ?? before);
    const mark = document.createElement("span");
    mark.className = "change-mark";
    mark.textContent = sign === "@" ? "⋯" : sign === "-" ? "−" : sign;
    const code = document.createElement("span");
    code.className = "change-code";
    code.textContent = text;
    row.append(number, mark, code);
    return row;
  }));
  body.append(rows);
  if (file.more) {
    const more = document.createElement("p");
    more.className = "change-note";
    more.textContent = t.more(file.more);
    body.append(more);
  }
  return body;
}

// ---------- the page as the office saw it ----------

let previewKey = "";

// Commands from the project's .ai-review.toml that wait for the user's OK before they run (checks.py).
function renderChecks(pending) {
  const panel = $("project-checks");
  panel.hidden = !pending;
  if (!pending) return;
  // Text nodes only: the commands come from the project, never markup.
  $("checks-list").replaceChildren(...pending.commands.map((command) => {
    const item = document.createElement("li");
    const code = document.createElement("code");
    code.textContent = command;
    item.append(code);
    return item;
  }));
  panel.dataset.digest = pending.digest;
}

function renderPreview(preview) {
  const box = $("preview");
  box.hidden = !preview;
  if (!preview) return;
  // Rebuilt only when the look changes, so the pictures don't flicker with every update.
  const key = JSON.stringify([lang, preview]);
  if (key === previewKey) return;
  previewKey = key;
  const t = S();
  const looking = preview.state === "looking";
  box.dataset.state = preview.state;
  $("preview-refresh").disabled = looking;
  const when = preview.time ? new Date(preview.time * 1000).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" }) : "";
  $("preview-note").textContent = looking ? t.preview_looking
    : preview.state === "no_browser" ? t.preview_no_browser
      : preview.state === "failed" ? t.preview_failed(preview.error || "")
        : t.preview_seen(preview.page, when);
  const open = $("preview-open");
  open.hidden = !preview.port;
  if (preview.port) {
    // The office serves the page on a port of its own, at whatever name this page was opened by.
    open.href = `${location.protocol}//${location.hostname}:${preview.port}/${preview.page === "index.html" ? "" : preview.page}`;
  }
  $("preview-shots").replaceChildren(...(preview.shots || []).map((shot) => {
    const link = document.createElement("a");
    link.href = `/preview/${shot.file}?t=${preview.time || 0}`;
    link.target = "_blank";
    link.rel = "noopener";
    link.className = `shot ${shot.device}`;
    const img = document.createElement("img");
    img.src = link.href;
    img.alt = t.shot_alt[shot.device] || shot.device;
    link.append(img);
    return link;
  }));
  const items = (texts) => texts.map((text) => {
    const li = document.createElement("li");
    li.textContent = text;
    return li;
  });
  $("preview-problems").replaceChildren(...items(preview.problems || []));
  const faint = preview.faint || [];
  const label = document.createElement("li");
  label.className = "label";
  label.textContent = t.preview_faint;
  $("preview-faint").replaceChildren(...(faint.length ? [label, ...items(faint)] : []));
}

// ---------- frontren's styles ----------

let stylesKey = "";

function renderStyles(s, busy) {
  const t = S();
  const frontren = s.agents.frontend?.status;
  $("btn-styles").disabled = frontren === "thinking" || frontren === "working";
  $("btn-styles-stop").disabled = frontren !== "thinking";
  const list = $("style-cards");
  // Rebuild only when the styles change, so open details stay open when one is chosen.
  const key = JSON.stringify([lang, s.styles]);
  if (key !== stylesKey) {
    const names = (styles) => (styles?.directions || []).map((d) => d.name).join("\n");
    const same = stylesKey && names(JSON.parse(stylesKey)[1]) === names(s.styles);
    const open = same ? [...list.querySelectorAll("details")].map((d) => d.open) : [];
    stylesKey = key;
    const directions = s.styles?.directions || [];
    loadFonts(directions);
    list.replaceChildren(...directions.map((direction, index) => styleCard(direction, index, s.styles, t)));
    list.querySelectorAll("details").forEach((d, i) => (d.open = Boolean(open[i])));
  }
  // Writing DESIGN.md waits while a developer works or checkren reviews.
  list.querySelectorAll(".style-choose").forEach((button) => (button.disabled = busy));
}

// The colors a preview needs, by the token the office gave each one, whatever language its role is in.
function pick(palette, token, fallback) {
  return (palette.find((swatch) => swatch.token === token) || palette[fallback] || palette[0]).hex;
}

// Black or white, whichever reads better on a color: the text of a button in the accent color.
function readableOn(hex) {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const v = parseInt(hex.slice(at, at + 2), 16) / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 ? "#000000" : "#ffffff";
}

function styleCard(direction, index, styles, t) {
  const li = document.createElement("li");
  li.className = "style";
  li.dataset.chosen = String(styles.chosen === index);

  const head = document.createElement("div");
  head.className = "idea-head";
  const name = document.createElement("strong");
  name.textContent = direction.name;
  const mood = document.createElement("span");
  mood.className = "mood";
  mood.textContent = direction.mood;
  head.append(name, mood);
  if (styles.recommended === index) {
    const star = document.createElement("span");
    star.className = "star";
    star.textContent = `★ ${t.recommended}`;
    head.append(star);
  }

  const swatches = document.createElement("div");
  swatches.className = "swatches";
  swatches.setAttribute("role", "img");
  swatches.setAttribute("aria-label", direction.palette.map((swatch) => `${swatch.role} ${swatch.hex}`).join(", "));
  swatches.append(...direction.palette.map((swatch) => {
    const chip = document.createElement("span");
    chip.className = "swatch";
    chip.style.background = swatch.hex; // checked as #rrggbb by the server
    chip.title = `${swatch.role}: ${swatch.hex}`;
    return chip;
  }));

  // A small piece of interface in this style: its colors and its two fonts.
  const preview = document.createElement("div");
  preview.className = "style-preview";
  const background = pick(direction.palette, "background", 0);
  preview.style.background = background;
  preview.style.color = pick(direction.palette, "text", 1);
  preview.style.fontFamily = fontStack(direction.body_font);
  const title = document.createElement("strong");
  title.textContent = direction.name;
  title.style.fontFamily = fontStack(direction.heading_font);
  const fonts = document.createElement("span");
  fonts.textContent = t.fonts(direction.heading_font, direction.body_font);
  const button = document.createElement("span");
  button.className = "preview-button";
  button.textContent = t.preview_button;
  const accent = pick(direction.palette, "accent", 2);
  button.style.background = accent;
  button.style.color = readableOn(accent);
  preview.append(title, fonts, button);

  const summary = document.createElement("p");
  richText(summary, direction.summary);

  const details = document.createElement("details");
  const more = document.createElement("summary");
  more.textContent = t.style_more;
  const body = document.createElement("div");
  body.className = "brief";
  for (const [label, text] of [[t.style_shapes, direction.shapes], [t.style_components, direction.components],
    [t.style_fits, direction.fits]]) {
    const p = document.createElement("p");
    const strong = document.createElement("strong");
    strong.textContent = label;
    const span = document.createElement("span");
    richText(span, text);
    p.append(strong, " ", span);
    body.append(p);
  }
  if (direction.references.length) {
    const refs = document.createElement("ul");
    refs.className = "references";
    refs.append(...direction.references.map((ref) => {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.textContent = ref.title;
      if (/^https?:\/\//i.test(ref.url)) {
        link.href = ref.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
      }
      item.append(link, ` — ${ref.take}`);
      return item;
    }));
    body.append(refs);
  }
  details.append(more, body);

  const choose = document.createElement("button");
  choose.type = "button";
  choose.className = "btn style-choose";
  choose.dataset.index = String(index);
  choose.textContent = styles.chosen === index ? t.chosen_style : t.choose_style;
  choose.setAttribute("aria-label", `${choose.textContent}: ${direction.name}`);

  li.append(head, swatches, preview, summary, details, choose);
  return li;
}

// The fonts a direction names, from Google Fonts like the page's own; each is fetched once.
const loadedFonts = new Set();

function loadFonts(directions) {
  for (const direction of directions) {
    for (const family of [direction.heading_font, direction.body_font]) {
      const name = String(family || "").trim();
      if (!name || loadedFonts.has(name) || loadedFonts.size >= 24) continue;
      loadedFonts.add(name);
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(name).replace(/%20/g, "+")}&display=swap`;
      document.head.append(link);
    }
  }
}

// A font name as a CSS string, so no name can break out of the font-family value.
function fontStack(name) {
  return `${JSON.stringify(String(name))}, system-ui, sans-serif`;
}

// The developer who has the current task; its review notes go back to it.
function ownerOf(s) {
  return DEVELOPERS.includes(s?.owner) ? s.owner : "backend";
}

function handoffButton(index, title, developer, label, className) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `btn idea-handoff ${className}`;
  button.dataset.index = String(index);
  button.dataset.developer = developer;
  button.textContent = label;
  // Every card has the same buttons, so a screen reader also hears which idea each one gives away.
  button.setAttribute("aria-label", `${label}: ${title}`);
  return button;
}

function ideaCard(idea, index, t, queued) {
  const li = document.createElement("li");
  li.className = "idea";
  li.dataset.recommended = String(idea.recommended);
  li.dataset.handed = String(idea.handed);

  const head = document.createElement("div");
  head.className = "idea-head";
  const title = document.createElement("strong");
  title.textContent = idea.title;
  const scope = document.createElement("span");
  scope.className = `scope ${idea.scope}`;
  scope.textContent = t.scope[idea.scope] || idea.scope;
  // idearen's pick of who builds it; the other developer can still take it.
  const developer = DEVELOPERS.includes(idea.developer) ? idea.developer : "backend";
  const other = developer === "backend" ? "frontend" : "backend";
  const who = document.createElement("span");
  who.className = "dev-tag";
  who.dataset.developer = developer;
  who.textContent = `→ ${t.names[developer]}`;
  head.append(title, scope, who);
  if (idea.recommended) {
    const star = document.createElement("span");
    star.className = "star";
    star.textContent = `★ ${t.recommended}`;
    head.append(star);
  }

  const pitch = document.createElement("p");
  richText(pitch, idea.pitch);
  const why = document.createElement("p");
  why.className = "why";
  richText(why, idea.why);

  const details = document.createElement("details");
  const summary = document.createElement("summary");
  summary.textContent = t.brief(t.names[developer]);
  const brief = document.createElement("div");
  brief.className = "brief";
  richText(brief, idea.task);
  details.append(summary, brief);
  if (idea.ui) {
    // what idearen wants the interface to be and feel like; frontren picks the style
    const ui = document.createElement("div");
    ui.className = "brief ui-brief";
    const label = document.createElement("strong");
    label.textContent = t.interface;
    const text = document.createElement("span");
    richText(text, idea.ui);
    ui.append(label, " ", text);
    details.append(ui);
  }

  const actions = document.createElement("div");
  actions.className = "idea-actions";
  if (idea.handed) {
    const label = queued ? t.queued : t.handed(t.names[developer]);
    actions.append(handoffButton(index, idea.title, developer, `✓ ${label}`, "main"));
  } else {
    const later = handoffButton(index, idea.title, developer, t.to_queue, "other");
    later.dataset.later = "true";
    actions.append(
      handoffButton(index, idea.title, developer, t.hand_off(t.names[developer]), "main"),
      handoffButton(index, idea.title, other, t.hand_other(t.names[other]), "ghost other"),
      later,
    );
  }

  li.append(head, pitch, why, details, actions);
  return li;
}

let verdictKey = "";

function renderVerdict(v, owner) {
  // Rebuild only when the verdict changes, so text someone is selecting stays selected.
  const key = JSON.stringify([lang, v, owner]);
  if (key === verdictKey) return;
  verdictKey = key;
  const t = S();
  const box = $("verdict");
  box.hidden = !v;
  if (!v) return;
  box.dataset.approved = String(v.approved);
  box.dataset.sent = String(Boolean(v.sent));
  $("verdict-stamp").textContent = v.approved ? "✓" : "✗";
  $("verdict-title").textContent = v.sent ? t.verdict_sent(t.names[owner]) : v.approved ? t.verdict_approved : t.verdict_rejected;
  const n = v.issues.length;
  const blocking = v.issues.filter((i) => i.severity === "critical" || i.severity === "major").length;
  const reasons = v.checks.filter((c) => !c.passed).map((c) => t.check_failed(c.command));
  if (blocking) reasons.push(t.serious(blocking));
  $("verdict-reasons").textContent = reasons.join(" · ") || (n ? t.non_blocking(n) : t.no_notes);
  richText($("verdict-summary"), v.summary);

  $("verdict-checks").replaceChildren(...v.checks.map((c) => {
    const li = document.createElement("li");
    li.className = c.passed ? "pass" : "fail";
    li.textContent = `${c.passed ? "✓" : "✗"} ${c.command}`;
    return li;
  }));

  $("verdict-issues").replaceChildren(...v.issues.map((i) => {
    const li = document.createElement("li");
    const head = document.createElement("div");
    head.className = "issue-head";
    const sev = document.createElement("span");
    sev.className = `sev ${i.severity}`;
    sev.textContent = i.severity;
    const title = document.createElement("strong");
    richText(title, i.title);
    head.append(sev, title);
    if (i.file) {
      const where = document.createElement("span");
      where.className = "issue-where";
      where.textContent = i.line ? `${i.file}:${i.line}` : i.file;
      head.append(where);
    }
    const why = document.createElement("p");
    why.className = "why";
    richText(why, i.explanation);
    const fix = document.createElement("p");
    fix.className = "fix";
    richText(fix, `${t.how_to_fix} ${i.suggestion}`);
    li.append(head, why, fix);
    return li;
  }));
}

function logItem(entry) {
  const li = document.createElement("li");
  li.dataset.agent = entry.agent;
  li.dataset.kind = entry.kind;
  const who = document.createElement("span");
  who.className = "who";
  who.dataset.agent = entry.agent;
  who.dataset.time = entry.time;
  renderWho(who);
  const text = document.createElement("span");
  text.className = "text";
  if (entry.kind === "tool") text.textContent = `→ ${entry.text}`;
  else if (entry.kind === "skill") text.textContent = `✦ ${entry.text}`;
  else richText(text, entry.text);
  li.append(who, text);
  return li;
}

function renderWho(who) {
  const { agent, time } = who.dataset;
  const when = new Date(time * 1000).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  who.textContent = `${S().names[agent] || agent} · ${when}`;
}

function addLog(entry) {
  log.push(entry);
  if (log.length > LOG_KEEP) log.shift();
  const feed = $("feed");
  const nearBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 40;
  feed.appendChild(logItem(entry));
  if (feed.children.length > LOG_KEEP) feed.firstElementChild.remove();
  $("feed-empty").hidden = true;
  if (nearBottom) feed.scrollTop = feed.scrollHeight;
  if (drawerAgent && entry.agent === drawerAgent) renderDrawerLog();
}

// ---------- drawer ----------

function openDrawer(agent, opener) {
  drawerAgent = agent;
  drawerOpener = opener || document.activeElement;
  const drawer = $("drawer");
  drawer.dataset.agent = agent;
  renderDrawer();
  renderDrawerLog();
  window.OfficeScene?.drawPortrait($("drawer-portrait"), agent);
  document.body.classList.add("drawer-open");
  drawer.classList.add("open");
  $("drawer-close").focus({ preventScroll: true });
}

function closeDrawer() {
  if (!drawerAgent) return;
  drawerAgent = null;
  $("drawer").classList.remove("open");
  document.body.classList.remove("drawer-open");
  if (drawerOpener && document.contains(drawerOpener)) drawerOpener.focus({ preventScroll: true });
}

function renderDrawer() {
  if (!state || !drawerAgent) return;
  const t = S();
  const agent = state.agents[drawerAgent];
  $("drawer-title").textContent = t.names[drawerAgent];
  $("drawer-status").textContent = `${t.roles[drawerAgent]} · ${statusText(drawerAgent, agent.status)}`;
  $("drawer").dataset.status = agent.status;
  richText($("drawer-bubble"), agent.bubble);

  const skills = state.skills?.[drawerAgent] || [];
  const list = $("drawer-skills");
  if (!skills.length) {
    const li = document.createElement("li");
    li.className = "skill empty";
    li.textContent = t.no_skills;
    list.replaceChildren(li);
  } else {
    list.replaceChildren(...skills.map((skill) => {
      const li = document.createElement("li");
      li.className = "skill";
      li.dataset.active = String(skill.name === agent.skill);
      const name = document.createElement("strong");
      name.textContent = skill.name;
      if (skill.name === agent.skill) {
        const badge = document.createElement("em");
        badge.textContent = t.in_use;
        name.append(" ", badge);
      }
      const about = document.createElement("span");
      about.textContent = skill.label;
      li.append(name, about);
      return li;
    }));
  }
  renderChoices();
}

let choicesKey = "";

// The agent's model and effort. Rebuilt only when they change, so an open list stays open.
function renderChoices() {
  const key = JSON.stringify([lang, drawerAgent, state.choices[drawerAgent], state.defaults]);
  if (key === choicesKey) return;
  choicesKey = key;
  const t = S();
  const choice = state.choices[drawerAgent];
  const { model, effort } = state.defaults;
  const autoEffort = drawerAgent === "reviewer" ? t.auto_review_effort : t.auto_claude_code;
  fillSelect($("drawer-model"), model ? t.auto_from(model) : t.auto_claude_code,
    state.model_choices.map((m) => [m, t.models[m] || m]), choice.model);
  fillSelect($("drawer-effort"), effort ? t.auto_from(effort) : autoEffort,
    state.effort_choices.map((e) => [e, e]), choice.effort);
}

function fillSelect(select, autoLabel, options, value) {
  select.replaceChildren(...[["", autoLabel], ...options].map(([optionValue, label]) => {
    const option = document.createElement("option");
    option.value = optionValue;
    option.textContent = label;
    return option;
  }));
  select.value = value || "";
}

async function sendChoice() {
  const sent = await post("/api/choice", {
    agent: drawerAgent,
    model: $("drawer-model").value,
    effort: $("drawer-effort").value,
  });
  if (!sent && drawerAgent) {
    // Show what the server still has instead of the choice it refused.
    choicesKey = "";
    renderDrawer();
  }
}

// The agent's own activity; rebuilt only when it gets a new entry, not on every state update.
function renderDrawerLog() {
  const list = $("drawer-log");
  const mine = log.filter((e) => e.agent === drawerAgent).slice(-40);
  if (!mine.length) {
    const li = document.createElement("li");
    li.className = "empty-item";
    li.textContent = S().no_activity;
    list.replaceChildren(li);
    return;
  }
  list.replaceChildren(...mine.map(logItem));
}

// Keep Tab inside the open drawer.
function trapFocus(e) {
  if (e.key !== "Tab" || !drawerAgent) return;
  const focusable = [...$("drawer").querySelectorAll("button, [href], select, textarea, input, [tabindex]:not([tabindex='-1'])")]
    .filter((el) => !el.disabled && el.offsetParent !== null);
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault(); }
  else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
}

// ---------- how the agents look ----------

// The user's pick (office/looks.py): asked for the first time anyone opens the office, and from any
// agent's card after that. The dialog puts each choice on the office behind it as it is made.
let savedLooks = null; // what is saved; null until the user has picked once
let draftLooks = null; // what the dialog shows
let looksFirstTime = false;

let savedRoom = null; // the room as decorated; null until the user has decorated it once
let draftRoom = null;
let roomFirstTime = false;
let roomAskNext = false; // first time: the room comes right after the team

async function loadLooks() {
  try {
    const [looksResponse, roomResponse] = await Promise.all([fetch("/api/looks"), fetch("/api/room")]);
    if (!looksResponse.ok || !roomResponse.ok) return;
    const looks = await looksResponse.json();
    const decorated = await roomResponse.json();
    savedLooks = looks.looks;
    savedRoom = decorated.room;
    window.OfficeScene?.setLooks(savedLooks);
    window.OfficeScene?.setRoom(savedRoom);
    if (looks.first_time) {
      roomAskNext = decorated.first_time;
      openLooks(null, true);
    } else if (decorated.first_time) {
      openRoom(true);
    }
  } catch {
    // The office keeps its own looks.
  }
}

function openRoom(firstTime = false) {
  const scene = window.OfficeScene;
  if (!scene) return;
  roomFirstTime = firstTime;
  draftRoom = { ...scene.defaultRoom(), ...(savedRoom || {}) };
  if (drawerAgent) closeDrawer();
  renderRoom();
  $("stage").scrollIntoView({ block: "nearest" });
  $("room-dialog").showModal();
}

function renderRoom() {
  const scene = window.OfficeScene;
  const t = S().room;
  const { walls, floors, arts, extras } = scene.roomOptions;
  $("room-title").textContent = t.title;
  $("room-intro").textContent = t.intro;
  $("room-done").textContent = S().looks.done;
  $("room-close").setAttribute("aria-label", S().looks.close);
  scene.setRoom(draftRoom);
  const one = (part) => [(value) => draftRoom[part] === value, (value) => {
    draftRoom = { ...draftRoom, [part]: value };
    scene.setRoom(draftRoom);
  }];
  $("room-options").replaceChildren(
    choiceRow(t.wall, Object.entries(walls).map(([value, wall]) => [
      value, t.walls[value], `linear-gradient(${wall.top} 0 55%, ${wall.wains2} 55% 100%)`,
    ]), ...one("wall")),
    choiceRow(t.floor, Object.entries(floors).map(([value, floor]) => [
      value, t.floors[value], `linear-gradient(135deg, ${floor.light} 0 50%, ${floor.base} 50% 100%)`,
    ]), ...one("floor")),
    choiceRow(t.art, arts.map((value) => [value, t.arts[value], null]), ...one("art")),
    choiceRow(t.extras, extras.map((value) => [value, t.extra_names[value], null]), (value) => draftRoom[value], (value) => {
      draftRoom = { ...draftRoom, [value]: !draftRoom[value] };
      scene.setRoom(draftRoom);
    }),
  );
}

async function saveRoom() {
  try {
    const res = await fetch("/api/room", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ room: draftRoom }),
    });
    const data = await res.json();
    if (!res.ok) {
      toast(data.error || S().error_status(res.status));
      return false;
    }
    savedRoom = data.room;
    window.OfficeScene?.setRoom(savedRoom);
    return true;
  } catch {
    toast(S().no_connection);
    return false;
  }
}

function openLooks(agent, firstTime = false) {
  const scene = window.OfficeScene;
  if (!scene) return;
  looksFirstTime = firstTime;
  draftLooks = { ...scene.defaultLooks(), ...(savedLooks || {}) };
  if (drawerAgent) closeDrawer();
  renderLooks();
  $("looks-dialog").showModal();
  if (agent) $(`look-${agent}`)?.scrollIntoView({ block: "nearest" });
}

function renderLooks() {
  const scene = window.OfficeScene;
  const t = S();
  const { styles, hair, skin } = scene.lookOptions;
  $("looks-title").textContent = t.looks.title;
  $("looks-intro").textContent = t.looks.intro;
  $("looks-shuffle").textContent = t.looks.shuffle;
  $("looks-done").textContent = t.looks.done;
  $("looks-close").setAttribute("aria-label", t.looks.close);
  scene.setLooks(draftLooks);
  $("looks-grid").replaceChildren(...AGENTS.map((agent) => {
    const card = document.createElement("section");
    card.className = "look-card";
    card.id = `look-${agent}`;
    card.dataset.agent = agent;
    const head = document.createElement("header");
    const portrait = document.createElement("canvas");
    portrait.className = "portrait";
    portrait.setAttribute("aria-hidden", "true");
    scene.drawPortrait(portrait, agent);
    const who = document.createElement("div");
    const name = document.createElement("h3");
    name.textContent = t.names[agent];
    const role = document.createElement("p");
    role.textContent = t.roles[agent];
    who.append(name, role);
    head.append(portrait, who);
    card.append(
      head,
      lookRow(agent, "style", t.looks.style, styles.map((value) => [value, t.looks.styles[value], null])),
      lookRow(agent, "hair", t.looks.hair, Object.entries(hair).map(([value, [color]]) => [value, t.looks.hairs[value], color])),
      lookRow(agent, "skin", t.looks.skin, Object.entries(skin).map(([value, color]) => [value, t.looks.skins[value], color])),
    );
    return card;
  }));
}

// A row of choices: words, or swatches for options that have a color. `isOn` says which are pressed
// (one for a pick, any for switches); `choose` applies a click.
function choiceRow(title, options, isOn, choose) {
  const row = document.createElement("div");
  row.className = "look-row";
  row.setAttribute("role", "group");
  row.setAttribute("aria-label", title);
  const label = document.createElement("span");
  label.className = "look-label";
  label.textContent = title;
  const choices = document.createElement("div");
  choices.className = "look-choices";
  const buttons = [];
  for (const [value, text, color] of options) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = color ? "swatch" : "chip";
    if (color) {
      button.style.background = color;
      button.title = text;
      button.setAttribute("aria-label", text);
    } else {
      button.textContent = text;
    }
    button.setAttribute("aria-pressed", String(isOn(value)));
    button.addEventListener("click", () => {
      choose(value);
      for (const [other, otherValue] of buttons) other.setAttribute("aria-pressed", String(isOn(otherValue)));
    });
    buttons.push([button, value]);
    choices.append(button);
  }
  row.append(label, choices);
  return row;
}

// One part of a look: words for the hairstyles, swatches for the colors.
function lookRow(agent, part, title, options) {
  return choiceRow(title, options, (value) => draftLooks[agent][part] === value, (value) => {
    draftLooks[agent] = { ...draftLooks[agent], [part]: value };
    window.OfficeScene.setLooks(draftLooks);
    window.OfficeScene.drawPortrait($(`look-${agent}`).querySelector(".portrait"), agent);
  });
}

async function saveLooks() {
  try {
    const res = await fetch("/api/looks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ looks: draftLooks }),
    });
    const data = await res.json();
    if (!res.ok) {
      toast(data.error || S().error_status(res.status));
      return false;
    }
    savedLooks = data.looks;
    window.OfficeScene?.setLooks(savedLooks);
    return true;
  } catch {
    toast(S().no_connection);
    return false;
  }
}

function shuffleLooks() {
  const { styles, hair, skin } = window.OfficeScene.lookOptions;
  const any = (list) => list[Math.floor(Math.random() * list.length)];
  for (const agent of AGENTS) {
    draftLooks[agent] = { style: any(styles), hair: any(Object.keys(hair)), skin: any(Object.keys(skin)) };
  }
  renderLooks();
}

// ---------- server ----------

function toast(message) {
  const el = $("toast");
  // An open window covers the page, and the toast with it, so the toast goes into the window.
  (document.querySelector("dialog[open]") || document.body).append(el);
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (el.hidden = true), Math.max(4000, message.length * 60)); // time to read it
}

// Once a line is crossed out the next one moves under the pointer, and a double click takes that too.
const SECOND_CLICK_MS = 300;
let crossedAt = -SECOND_CLICK_MS;

function crossedTwice(click) {
  if (click.timeStamp - crossedAt < SECOND_CLICK_MS) return true;
  crossedAt = click.timeStamp;
  return false;
}

const unanswered = new Set();

async function post(path, body = {}) {
  const text = JSON.stringify(body);
  const request = path + text;
  if (unanswered.has(request)) return false; // the second click of a double click
  unanswered.add(request);
  try {
    const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: text });
    const data = await res.json();
    if (res.ok) {
      render(data);
      return true;
    }
    toast(data.error || S().error_status(res.status));
  } catch {
    toast(S().no_connection);
  } finally {
    unanswered.delete(request);
  }
  // Put back what the server still has, so a switch the user flipped does not claim it took effect.
  if (state) render(state);
  return false;
}

let events = null;

function connect() {
  const conn = $("conn");
  events = new EventSource("/api/events");
  events.onopen = () => {
    conn.dataset.state = "online";
    conn.textContent = S().online;
    newest = 0; // the office may have been started again, and counts from the beginning
    // The server replays the recent log on every (re)connect.
    log.length = 0;
    $("feed").replaceChildren();
    $("feed-empty").hidden = false;
    if (drawerAgent) renderDrawerLog();
  };
  events.onerror = () => {
    conn.dataset.state = "offline";
    conn.textContent = S().offline;
  };
  events.onmessage = (msg) => {
    const event = JSON.parse(msg.data);
    if (event.type === "version") {
      // The office was started again, and is another version now: so is its page.
      if (event.version === newer || (version !== null && event.version !== version)) location.replace("/");
      version = event.version;
    } else if (event.type === "state") render(event.state);
    else if (event.type === "log") addLog(event.entry);
    else if (event.type === "notice") ring(event);
    else if (event.type === "reload") reloadPage();
    else if (event.type === "rest" && document.hidden) {
      // Too many tabs are open for them all to stay connected: this one is back when it is looked at.
      events.close();
      events = null;
    }
  };
}

document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !events) connect();
});

// ---------- calling the user ----------

// The server says when the office starts waiting for the user (`_notice` in core.py). The tab's title
// always shows it; with the bell on, the page also plays a short tune and sends a notification.
let bell = false;
let audio = null;
let shown = null; // the notification on the screen

const PAGE_TITLE = document.title;
const MARKS = { done: "✓", problem: "!", question: "?" };
// On one voice, like an old console: [pitch in Hz, when it starts, how long it lasts, in seconds].
const TUNES = {
  done: [[523, 0, 0.1], [659, 0.1, 0.1], [784, 0.2, 0.1], [1047, 0.3, 0.3]],
  problem: [[392, 0, 0.16], [294, 0.18, 0.34]],
  question: [[587, 0, 0.12], [587, 0.16, 0.12], [880, 0.32, 0.26]],
};

const pause = (ms, value) => new Promise((resolve) => setTimeout(resolve, ms, value));
const watching = () => !document.hidden && document.hasFocus();

function setBell(on) {
  bell = on;
  $("btn-bell").setAttribute("aria-pressed", String(on));
}

// Browsers keep a page silent until someone clicks in it, so the first click wakes the sound.
function wakeSound() {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!bell || audio || !Context) return;
  audio = new Context();
  audio.resume().then(restSound, () => {});
}

// Open sound keeps a computer awake, so it closes again a moment after the last tune.
function restSound() {
  clearTimeout(restSound.timer);
  restSound.timer = setTimeout(() => audio.suspend(), 2000);
}

// Plays a tune, and says whether it could be heard.
async function play(kind) {
  if (!audio) return false;
  clearTimeout(restSound.timer);
  // A tune that can't start now must not come out later, at some unrelated click.
  if (!await Promise.race([audio.resume().then(() => true, () => false), pause(700, false)])) return false;
  const volume = audio.createGain();
  volume.gain.value = 0.07;
  volume.connect(audio.destination);
  for (const [pitch, at, length] of TUNES[kind]) {
    const start = audio.currentTime + 0.03 + at;
    const voice = audio.createOscillator();
    const fade = audio.createGain();
    voice.type = "square";
    voice.frequency.value = pitch;
    fade.gain.setValueAtTime(1, start);
    fade.gain.exponentialRampToValueAtTime(0.01, start + length);
    voice.connect(fade).connect(volume);
    voice.start(start);
    voice.stop(start + length);
  }
  restSound();
  return true;
}

async function ring(notice) {
  if (!watching()) document.title = `${MARKS[notice.kind]} ${PAGE_TITLE}`;
  if (!bell) return;
  if (!navigator.locks) {
    await call(notice);
    return;
  }
  // Every start of the office opens a tab, and one of them is enough to ring: the one being watched,
  // which asks first, or else whichever comes first.
  if (!watching()) await pause(200);
  await navigator.locks.request(`rens-office ${notice.kind} ${notice.text}`, { ifAvailable: true }, async (lock) => {
    if (!lock) return;
    await call(notice);
    await pause(3000);
  });
}

async function call(notice) {
  const heard = await play(notice.kind);
  if (watching() || window.Notification?.permission !== "granted") return;
  const project = state?.project?.name;
  try {
    shown = new Notification(project ? `${PAGE_TITLE} · ${project}` : PAGE_TITLE, {
      body: notice.text, icon: face(notice.agent), tag: "rens-office", renotify: true, silent: heard,
    });
    shown.addEventListener("click", () => window.focus());
  } catch {
    // Browsers on phones have the permission but show nothing sent this way.
  }
}

// The agent's portrait as a picture for the notification.
function face(agent) {
  if (!AGENTS.includes(agent) || !window.OfficeScene) return undefined;
  const small = document.createElement("canvas");
  window.OfficeScene.drawPortrait(small, agent);
  const big = document.createElement("canvas");
  big.width = big.height = 160;
  const c = big.getContext("2d");
  c.imageSmoothingEnabled = false;
  c.drawImage(small, 0, 0, big.width, big.height);
  return big.toDataURL();
}

// The user is back: nothing calls any more.
function answerCall() {
  if (!watching()) return;
  document.title = PAGE_TITLE;
  shown?.close();
  shown = null;
}

window.addEventListener("focus", answerCall);
document.addEventListener("visibilitychange", answerCall);
document.addEventListener("click", wakeSound);

$("btn-bell").addEventListener("click", async () => {
  setBell(!bell);
  try {
    localStorage.setItem(BELL_KEY, bell ? "on" : "off");
  } catch {
    // storage can be unavailable (private mode); the bell still works for this visit
  }
  if (!bell) return;
  wakeSound();
  play("done"); // so it is clear what the office sounds like
  const t = S().bell;
  if (!window.Notification) toast(t.sounds_only);
  else if (Notification.permission === "denied" || (await Notification.requestPermission()) === "denied") toast(t.blocked);
});

try {
  setBell(localStorage.getItem(BELL_KEY) === "on");
} catch {
  // private mode: the bell starts off
}

// ---------- wiring ----------

// Files attached to the next task or topic. Each is uploaded at once; the task names them.
const attached = { task: [], topic: [], style: [] };
let uploading = Promise.resolve(); // what is sent meanwhile waits for its files

const DOUBLE_CLICK_MS = 500;
let taskSentAt = -DOUBLE_CLICK_MS;
const onTheirWay = []; // tasks the office has not taken yet, each { text, files }
let sending = Promise.resolve(); // they go one after another, in the order they were given
const joinTasks = (texts) => texts.filter((text) => text.trim()).join("\n\n");

$("task-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = $("task-input");
  if (!input.value.trim()) {
    // The second click of a double click finds the field empty: the task has just left.
    if (performance.now() - taskSentAt > DOUBLE_CLICK_MS) toast(S().empty_task);
    input.focus();
    return;
  }
  const task = { text: input.value, files: [] };
  const [developer, toQueue] = [taskDeveloper, e.submitter === $("btn-queue")];
  // The field is free for the next task at once: the office can take seconds to start this one.
  onTheirWay.push(task);
  input.value = "";
  taskSentAt = performance.now();
  const itsFiles = takeFiles("task").then((files) => {
    task.files = files;
  });
  sending = sending.then(async () => {
    await itsFiles;
    // Ctrl+Enter sends the form while the agents work too; then the task waits in the queue.
    const path = toQueue || $("btn-task").disabled ? "/api/queue" : "/api/task";
    const taken = await post(path, { ...task, developer });
    onTheirWay.shift();
    if (taken) return;
    input.value = joinTasks([task.text, input.value]);
    giveBackFiles("task", task.files);
  });
});
$("task-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !e.repeat) $("task-form").requestSubmit();
});
$("btn-queue-start").addEventListener("click", () => post("/api/queue/start"));
$("question").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = $("question-input");
  if (input.value.trim()) sendAnswer(input.value);
  else input.focus();
});
$("btn-decide").addEventListener("click", () => sendAnswer(""));
$("btn-review").addEventListener("click", () => post("/api/review"));
$("btn-rework").addEventListener("click", () => post("/api/rework"));
$("btn-accept").addEventListener("click", () => post("/api/accept"));
$("btn-changes").addEventListener("click", () => openChanges());
$("changes-close").addEventListener("click", () => $("changes-dialog").close());
$("changes-accept").addEventListener("click", () => post("/api/accept"));
$("changes-throw").addEventListener("click", () => askToThrow(true));
$("changes-keep").addEventListener("click", () => askToThrow(false));
$("changes-throw-yes").addEventListener("click", () => post("/api/throw-away"));
$("btn-bring-back").addEventListener("click", () => post("/api/bring-back"));
$("btn-go-on").addEventListener("click", () => post("/api/go-on"));
for (const [id, path] of [["changes-undo", "/api/undo"], ["changes-redo", "/api/redo"]]) {
  $(id).addEventListener("click", () => {
    $(id).disabled = true; // git takes a moment; the office's answer switches the buttons
    post(path, { commit: changesOf });
  });
}
$("btn-stop").addEventListener("click", () => {
  const working = DEVELOPERS.find((dev) => state?.agents[dev]?.status === "working");
  post("/api/stop", { agent: working || "reviewer" });
});
$("limits").addEventListener("click", () => post("/api/limits"));

$("ideas-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("topic-input");
  if (!input.value.trim()) {
    toast(S().empty_topic);
    input.focus();
    return;
  }
  const files = await takeFiles("topic");
  if (!(await post("/api/ideas", { topic: input.value, files }))) giveBackFiles("topic", files);
});
$("btn-ideas-stop").addEventListener("click", () => post("/api/stop", { agent: "ideator" }));
$("idea-cards").addEventListener("click", (e) => {
  const button = e.target.closest(".idea-handoff");
  if (button && !button.disabled) {
    const { index, developer, later } = button.dataset;
    post("/api/handoff", { index: Number(index), developer, later: later === "true" });
  }
});

$("style-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const files = await takeFiles("style");
  // An empty brief is fine: frontren then works it out from the project and its task.
  if (!(await post("/api/styles", { brief: $("style-input").value, files }))) giveBackFiles("style", files);
});
$("btn-styles-stop").addEventListener("click", () => post("/api/stop", { agent: "frontend" }));
$("preview-refresh").addEventListener("click", () => post("/api/preview"));
for (const [id, allow] of [["checks-allow", true], ["checks-refuse", false]]) {
  // The list the user saw goes back with the answer, so a list changed since is never approved.
  $(id).addEventListener("click", () => post("/api/checks", { allow, digest: $("project-checks").dataset.digest }));
}
$("style-cards").addEventListener("click", (e) => {
  const button = e.target.closest(".style-choose");
  if (button && !button.disabled) post("/api/style", { index: Number(button.dataset.index) });
});

// ---------- who gets the task ----------

function setTaskDeveloper(developer) {
  taskDeveloper = DEVELOPERS.includes(developer) ? developer : "backend";
  document.querySelectorAll(".dev-switch button").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.developer === taskDeveloper));
  });
  $("task-form").dataset.developer = taskDeveloper;
  $("task-input").placeholder = S().task_placeholder[taskDeveloper];
  if (state?.agents) render(state); // the task button waits for a developer looking for a style
  try {
    localStorage.setItem(DEVELOPER_KEY, taskDeveloper);
  } catch {
    // storage can be unavailable (private mode); the choice still holds for this visit
  }
}

document.querySelectorAll(".dev-switch button").forEach((button) => {
  button.addEventListener("click", () => setTaskDeveloper(button.dataset.developer));
});

// ---------- files for the agents ----------

const MAX_FILE_BYTES = 20 * 1024 * 1024;

function renderFiles(kind) {
  $(`${kind}-files`).replaceChildren(...attached[kind].map((name, index) => {
    const li = document.createElement("li");
    li.className = "file-chip";
    const label = document.createElement("span");
    label.textContent = name;
    label.title = name;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "✕";
    remove.setAttribute("aria-label", S().remove_file(name));
    remove.addEventListener("click", (e) => {
      if (crossedTwice(e)) return;
      attached[kind].splice(index, 1);
      renderFiles(kind);
    });
    li.append(label, remove);
    return li;
  }));
}

// What is attached by now leaves the form once it is uploaded; a file added later is not among it.
function takeFiles(kind) {
  return uploading.then(() => {
    const files = attached[kind];
    attached[kind] = [];
    renderFiles(kind);
    return files;
  });
}

function giveBackFiles(kind, files) {
  attached[kind] = [...files, ...attached[kind]];
  renderFiles(kind);
}

function attachFiles(kind, files) {
  uploading = uploading.then(() => uploadFiles(kind, files));
}

async function uploadFiles(kind, files) {
  for (const file of files) {
    if (file.size > MAX_FILE_BYTES) {
      toast(S().file_too_big(file.name));
      continue;
    }
    const name = await uploadFile(file);
    if (name) {
      attached[kind].push(name);
      renderFiles(kind);
    }
  }
}

// JSON rather than a form upload: like every other request, a cross-site page can't send it.
async function uploadFile(file) {
  try {
    const res = await fetch("/api/upload", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: file.name, data: await readBase64(file) }),
    });
    const data = await res.json();
    if (res.ok) return data.name;
    toast(data.error || S().error_status(res.status));
  } catch {
    toast(S().no_connection);
  }
  return null;
}

function readBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

const FILE_FORMS = [["task", "task-form", "task-input"], ["topic", "ideas-form", "topic-input"], ["style", "style-form", "style-input"]];
for (const [kind, formId, inputId] of FILE_FORMS) {
  const picker = $(`${kind}-file-input`);
  $(`${kind}-attach`).addEventListener("click", () => picker.click());
  picker.addEventListener("change", () => {
    attachFiles(kind, [...picker.files]);
    picker.value = "";
  });

  const form = $(formId);
  form.addEventListener("dragover", (e) => {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    form.classList.add("dropping");
  });
  form.addEventListener("dragleave", (e) => {
    if (!form.contains(e.relatedTarget)) form.classList.remove("dropping");
  });
  form.addEventListener("drop", (e) => {
    form.classList.remove("dropping");
    if (!e.dataTransfer?.files.length) return;
    e.preventDefault();
    attachFiles(kind, [...e.dataTransfer.files]);
  });

  // A screenshot pasted into the text box comes as a file.
  $(inputId).addEventListener("paste", (e) => {
    const files = [...(e.clipboardData?.files || [])];
    if (!files.length) return;
    e.preventDefault();
    attachFiles(kind, files);
  });
}

// The page loads again on F5, when the project changes and when the office starts again. What was
// typed but not sent is there again after that, with its files: each tab has its own, by project.
const typedKey = () => `rens-office-typed ${state.project.path}`;

window.addEventListener("pagehide", () => {
  if (!state?.project) return;
  const typed = FILE_FORMS.map(([kind, , inputId]) => [kind, inputId, $(inputId).value, attached[kind]]);
  const [task] = typed; // with what the office has not taken yet
  task[2] = joinTasks([...onTheirWay.map(({ text }) => text), task[2]]);
  task[3] = [...onTheirWay.flatMap(({ files }) => files), ...task[3]];
  try {
    sessionStorage.setItem(typedKey(), JSON.stringify(typed));
  } catch {
    // storage can be unavailable (private mode) or full
  }
});

function putBackTyped() {
  let typed = null;
  try {
    typed = JSON.parse(sessionStorage.getItem(typedKey()));
  } catch {
    // nothing to put back
  }
  for (const [kind, inputId, text, files] of typed || []) {
    $(inputId).value ||= text;
    attached[kind] = files;
    renderFiles(kind);
  }
}

function sendAutopilot() {
  return post("/api/autopilot", {
    enabled: $("autopilot-toggle").checked,
    max_rounds: Number($("autopilot-rounds").value),
  });
}
$("autopilot-toggle").addEventListener("change", sendAutopilot);
$("autopilot-rounds").addEventListener("change", sendAutopilot);

document.querySelectorAll(".lang-switch button").forEach((button) => {
  button.addEventListener("click", () => {
    // The language is shared with the agents, so the server owns it.
    if (button.dataset.lang !== lang) post("/api/lang", { lang: button.dataset.lang });
  });
});

document.querySelectorAll("[data-drawer]").forEach((button) => {
  button.addEventListener("click", () => openDrawer(button.dataset.drawer, button));
});
window.addEventListener("office:agent-click", (e) => openDrawer(e.detail.agent, $("scene")));
$("drawer-close").addEventListener("click", closeDrawer);
$("drawer-look").addEventListener("click", () => openLooks(drawerAgent));
$("looks-shuffle").addEventListener("click", shuffleLooks);
$("looks-close").addEventListener("click", () => $("looks-dialog").close());
$("looks-done").addEventListener("click", async () => {
  if (await saveLooks()) {
    looksFirstTime = false;
    $("looks-dialog").close();
  }
});
$("looks-dialog").addEventListener("close", () => {
  if (looksFirstTime) {
    // However the first time ends, what is shown is kept, so the question is not asked again.
    looksFirstTime = false;
    saveLooks();
  } else {
    window.OfficeScene?.setLooks(savedLooks); // closed without Done: back to what was saved
  }
  if (roomAskNext) {
    roomAskNext = false;
    openRoom(true);
  }
});
$("btn-decorate").addEventListener("click", () => openRoom());
$("room-close").addEventListener("click", () => $("room-dialog").close());
$("room-done").addEventListener("click", async () => {
  if (await saveRoom()) {
    roomFirstTime = false;
    $("room-dialog").close();
  }
});
$("room-dialog").addEventListener("close", () => {
  if (roomFirstTime) {
    roomFirstTime = false;
    saveRoom();
    return;
  }
  window.OfficeScene?.setRoom(savedRoom);
});
$("btn-projects").addEventListener("click", () => projectAction("/api/projects/close"));
$("new-project-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = $("new-project-name");
  if (input.value.trim()) projectAction("/api/projects/new", { name: input.value });
});
$("open-folder-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = $("open-folder-path");
  if (input.value.trim()) projectAction("/api/projects/open", { path: input.value.trim() });
});
$("drawer-model").addEventListener("change", sendChoice);
$("drawer-effort").addEventListener("change", sendChoice);
$("drawer-backdrop").addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeDrawer();
  trapFocus(e);
});

// ---------- time of day ----------

const TIME_KEY = "ai-office-time";

function setTimeMode(mode) {
  document.querySelectorAll(".time-switch button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.time === mode)));
  window.OfficeScene?.setTimeMode(mode);
  try {
    localStorage.setItem(TIME_KEY, mode);
  } catch {
    // storage can be unavailable (private mode); the switch still works for this visit
  }
}

document.querySelectorAll(".time-switch button").forEach((button) => {
  button.addEventListener("click", () => setTimeMode(button.dataset.time));
});
window.addEventListener("office:rest", renderPlates);

let savedTime = "auto";
try {
  savedTime = localStorage.getItem(TIME_KEY) || "auto";
} catch {
  // keep "auto"
}

let savedDeveloper = "backend";
try {
  savedDeveloper = localStorage.getItem(DEVELOPER_KEY) || "backend";
} catch {
  // keep backren
}

applyLanguage(document.documentElement.lang); // the server sends the page in the office's language
setTaskDeveloper(savedDeveloper);
setTimeMode(savedTime);
connect();
checkClaude();
loadLooks();
