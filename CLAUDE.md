# InkBeat Studio — постійні правила розробки

Цей файл читається на початку кожної сесії розробки. Він не потрапляє у збірки: `tools/payload.sh` і `tools/make_update_zip.py` пакують лише `app`, `run.py`, `requirements.txt`, `update.json`, `fl_scripts`, `installer` та юридичні файли.

## Продукт
- Локальна музична студія InkBeat Studio (Windows — пріоритет; власник: i5-8265U, 8 ГБ RAM, MX230 2 ГБ, Windows 10 LTSC 2019 build 17763).
- Головний режим створення музики — «Редагований проєкт»: MIDI-ноти, інструменти, ефекти, автоматизація, мікс. Генерація готового аудіо, розбір на стеми й транскрипція — окремі інструменти, їх не видаляти.
- Повна директива власника: `docs/PRODUCT_VISION.md` (стисло) та історія рішень у `docs/DEVELOPMENT_STATUS.md`.

## Обов'язкові правила
- Мова спілкування з власником і текстів інтерфейсу — українська; англійський переклад через `/home/claude/i18n` → `app/ui/i18n_en.js`.
- Жодних коментарів у власному коді; існуючі коментарі у власному коді видаляти. Коментарі сторонніх бібліотек не чіпати.
- У застосунку, інтерфейсі, комітах і коді — жодних назв мовних моделей та асистентів, жодних підписів «згенеровано». Назви сторонніх моделей допустимі лише там, де вони потрібні для ліцензій (`THIRD_PARTY_NOTICES.txt`) і діагностики.
- Коміти без рядків співавторства асистента; короткі змістовні назви українською.
- Не переписувати історію Git для приховування способу розробки.
- Звіти про помилки — на inkbeat.mail@gmail.com через FormSubmit.
- Усе безкоштовно, без платних API, базова робота офлайн.
- Не вигадувати результати тестів. Якщо звук не прослуховано — так і писати.
- Не видаляти наявний функціонал; заміна компонента — лише з доведеною перевагою, міграцією й відкатом.
- Не допомагати з обходом детекторів генеративного контенту.

## Робочі шляхи (середовище розробки)
- Робоче дерево: `/home/claude/inkbeat`; клон GitHub: `/home/claude/inkbeat_studio` (`inkbeatstudio/InkBeat_studio`).
- Синхронізація дерева в клон — скрипт порівняння з нормалізацією кінців рядків (див. `docs/DEVELOPMENT_STATUS.md`).
- Робота ведеться в гілці `main` (рішення власника від 13.12.2026); перед кожним комітом — усі перевірки нижче.
- Сайт: `/home/claude/site_out` → архів `inkbeatstudio.github.io.zip` (у репозиторій сайту доступу немає).
- Документація для користувача: `/home/claude/docs_content.py` + `gen_docs.py`; довідка F1 — `app/ui/help.js`.

## Перевірки перед комітом
- `python3 -m pytest tests -q` — усі тести мають проходити.
- `for f in app/ui/*.js; do node --check $f; done`
- `python3 tools/music_benchmark.py --seeds 100` — порівняти з `docs/benchmark/` і не допустити регресій різноманітності чи помилок валідації.
- Якщо змінено `native/`, `dsp.js`, `sfui.js` або `native.js`: `cmake -S native -B /tmp/ibn_build -G Ninja && ninja -C /tmp/ibn_build && /tmp/ibn_build/inkbeat-core-tests`, потім `python3 tools/native_parity.py --bin /tmp/ibn_build/inkbeat-render` — усі випадки мають проходити.
- Якщо змінено розбір пісні (`project.py`, `rhythm.py`, `harmony.py`, `drums.py`, `drumnet.py`, `transcribe.py`, `cleanup.py`, `structure.py`): `INKBEAT_NATIVE_BIN=/tmp/ibn_build/inkbeat-render python3 tools/analysis_bench.py --songs 16 --compare docs/benchmark/analysis_stems_3.81.0.json` — без регресій.
- Пошук коментарів і заборонених назв у змінених файлах.

## Архітектура коротко
- Python (Flask на loopback) + вікно pywebview + аудіорушій WebAudio у `app/ui`. Деталі: `docs/ARCHITECTURE.md`.
- Рушій аранжувань: `app/engine/arranger` (контракт SongSpec, PPQ 960, версія `ENGINE_VERSION` у `contracts.py`). Будь-яка зміна, що змінює результат за тим самим seed, підвищує `ENGINE_VERSION`.
- Нативна міграція (C++): код у `native/`, план, стан зрізів і блокери — `docs/NATIVE_MIGRATION.md`. Будь-яка зміна звуку в WebAudio має повторюватися в нативному ядрі (і навпаки) з тестом паритету. Поки нативне ядро не має повного паритету, поточна реалізація лишається основною.
