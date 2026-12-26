# Стан розробки

Оновлено 25.12.2026. Цей файл описує поточний стан, а не історію: історія змін — `CHANGELOG.md`, повна директива власника — `docs/PRODUCT_VISION.md`.

## Поточна версія
- Гілка `main`, застосунок 4.1.2 (`app/engine/project.py`, `VERSION`), рушій аранжувань 2.1.0 (`app/engine/arranger/contracts.py`, `ENGINE_VERSION`).
- Зміна `VERSION` у `main` запускає збірку випуску (Release). Інші перевірки CI: tests (windows-latest, ubuntu-latest), native-win, Native core, windows-full.
- Еталон заміру рушія: `docs/benchmark/arranger_2.1.0.json`; еталон розбору пісень: `docs/benchmark/analysis_stems_3.96.0.json`.

## Середовище розробки
- Робота ведеться прямо в клоні `/home/claude/inkbeat_studio` (`inkbeatstudio/InkBeat_studio`). Окремого робочого дерева й скрипта синхронізації більше немає.
- Коміт: `git pull --rebase origin main`, потім `git -c user.name=inkbeatstudio -c user.email=yura.valyavsky@gmail.com commit` і `git push origin main`.
- Залежності: `pip install -r requirements.txt` (без pywebview) і `pytest`. Chrome — `/usr/bin/google-chrome`, playwright імпортується.
- Перевірка в браузері: `HOME=<тимчасова тека> python3 run.py --server 47807 --no-update`, playwright з `executable_path="/usr/bin/google-chrome"` і `--no-proxy-server`. Звук у середовищі розробки не прослуховується.
- `download.pytorch.org` заблоковано проксі: фонові спроби встановити модулі з цього сервера — шум, не помилка.

## Інструменти розробки (`tools/`)
- `tools/check_clean.py [база]` — шукає коментарі у власному коді й заборонені назви в доданих рядках (від `HEAD` або вказаної бази). Сторонні файли пропускаються.
- `tools/i18n_missing.js [файли] [--strict]` — знаходить рядки інтерфейсу без англійського перекладу тим самим алгоритмом, що й `tr()`.
- `tools/i18n_add.py pairs.json [--replace]` — додає пари «українською → англійською» в `app/ui/i18n_en.js`. Для довгих текстів потрібні ключі на рівні речень.
- `tools/export_presets.py` — після зміни пресетів у `app/ui/plugins.js` оновлює `app/engine/arranger/ui_presets.json` (на ньому тримаються рендер-оцінка й нативне ядро).
- `tools/music_benchmark.py --seeds 100 --out <тека>` — замір рушія; порівнювати з останнім `docs/benchmark/arranger_*.json`.
- `tools/native_parity.py --bin <inkbeat-render>` — паритет браузерного й нативного рушіїв.
- `tools/analysis_bench.py` — замір розбору пісень.

## Перевірки перед комітом
1. `python3 -m pytest tests -q`.
2. `for f in app/ui/*.js; do node --check $f; done`.
3. `python3 tools/check_clean.py`.
4. `node tools/i18n_missing.js` для змінених файлів інтерфейсу.
5. Якщо змінено рушій аранжувань — `tools/music_benchmark.py` і, якщо результат за тим самим seed змінився, підвищити `ENGINE_VERSION`.
6. Якщо змінено `native/`, `dsp.js`, `sfui.js` чи `native.js` — збірка ядра, `inkbeat-core-tests` і `tools/native_parity.py`.
7. Якщо змінено розбір пісні — `tools/analysis_bench.py` без регресій.

## Що де працює
- Створення інструментала: `app/engine/arranger` (SongSpec, PPQ 960). Під час «Створити» сервер збирає жанровий набір ударних і завантажує записані інструменти (`adapter.ensure_sounds`). Жанрові набори стають мультисемплами з живими тарілками (Sonic Pi) і перкусією (`vcsl_perc`).
- Після відкриття проєкту `arrOpen` під смужкою «Доводжу звучання» по черзі завантажує звуки, вирівнює гучність, запускає «Прослухати й покращити» (`doctor.js`) і за потреби заморожує синтезатори. «Слухати» в цей час ставиться в чергу.
- «Прослухати й покращити» перевіряє ноти, рівні, баланс частот, контраст приспіву, ширину стерео, простір, бас на телефоні й Master. Еталоном є жанрова крива разом із розібраними піснями користувача (`app/engine/mixrefs.py`, `/api/doctor/refs`).
- Спектр усюди вимірюється як енергія третьоктавної смуги (`thirdOctave`, `arrBandPow`, `mixrefs.curve`): рожевий шум має давати рівну лінію (`tests/test_spectrum.py`). Цільові криві — `ARG_REF` в `arranger.js`.
- Навчена модель: `app/engine/data/pop_model.json` (POP909, MIT), збирає `tools/build_pop_model.py <тека POP909>`, застосовує `app/engine/arranger/popmodel.py`. Кожна 9-та пісня відкладена для `tools/melody_realism.py`; результат — `docs/benchmark/melody_realism_2.0.0.json`. Після зміни мелодій міряти знову. Набір — поп.
- Біти електроніки: `loop_grooves.json` збирає `tools/build_beat_model.py <wav> <мітки>` із частини петель WaivOps (розпізнавач `tools/loop_beats.py`; на 60 власних петлях F: бочка 0,89, хети 0,86, малий 0,83). Ритми акордів і басу: `edm_model.json`, `tools/build_edm_model.py <midi>`. Застосовують `grooves.loop_pats` і `edmmodel.py`, частка 75 %, решта — правила. Фонк, дрил, днб, дабстеп, реггетон, афробіти: біти досі за правилами.
- Вбудований пакет `se1` (`app/content/analog`): клавіша на записах тримається близько 0,3 с, тому лише для коротких нот.
- «Навчити жанр»: `app/engine/arranger/learn.py`, дані в `~/.inkbeat/learned.json`, від 3 пісень на жанр; `reference.py` застосовує ритм, грув і баланс. Перевірено на трьох власних рендерах, розібраних зі стемів; на справжніх піснях не перевірено.
- Нативне ядро (`native/`) робить експорт, заморожування й доводку (`/native/quick`). Відтворення поки йде через браузерний рушій.
- Модулі (розділення, транскрипція, голос) встановлюються в `<папка програми>/data` на Windows (`app/engine/storage.py`).
- Розбір «Усі інструменти» (`separation.refine_all`): після «Максимум»/«Студія» модуль `allinst` (BS-RoFormer на 53 виходи, MIT) обраховує лише 10 потрібних виходів (`bandnet.load(keep=…)`) і ділить вокал та «інше» масками. Якість на справжніх піснях не перевірено.
- Самоперевірка: `tools/payload.sh` і `tools/make_update_zip.py` кладуть у збірку `app/manifest.json` (`app/engine/integrity.py`); інтерфейс перевіряє його через `/api/integrity` і відновлює через `/api/integrity/repair`.
- Сайт і генератор документації (`/home/claude/site_out`, `docs_content.py`, `gen_docs.py`) зникли разом зі старим середовищем; довідка F1 (`app/ui/help.js`) актуальна.

## Відомі прогалини
- Звук не прослуховано людиною: пресети синтезаторів, баланс і сила ефектів чекають оцінки власника.
- Хор і пан-флейта звучать з вбудованого GM-набору: вільного записаного хору не знайдено (у Discord SFZ GM Bank хор поки заглушка).
- Відтворення через нативне ядро ще не основне.
- Причина повідомлення «Зміни не збережено» на комп'ютері власника не встановлена; з 3.89.0 воно показує текст помилки.

## Наступні кроки
1. Власник слухає версії 3.89–3.94 у 4–5 жанрах і розбирає 2–3 пісні як еталон.
2. Розділення пісні на всі інструменти й точніший розбір (стеми та ціла пісня).
3. Швидший запуск (ліниве завантаження рідких модулів), самоперевірка файлів після оновлення, узгодженість вікон.
4. Відтворення нативним ядром.
