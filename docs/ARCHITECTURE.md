# Архітектура (фактичний стан, версія 3.24.x)

## Процеси
- **`run.py`** запускає локальний сервер Flask на `127.0.0.1:47800` (лише loopback) і відкриває вікно pywebview (Windows — WebView2). Якщо вікно недоступне, відкривається браузер. Повторний запуск передає фокус уже запущеному екземпляру.
- **`app/server.py`** — HTTP API (≈160 маршрутів): проєкти, розбір пісні, звуки, контент-пакети, модулі, оновлення, звіти, арранжувальник. Захист: перевірка `Host`, `Origin`, `Sec-Fetch-Site`.
- **Фонові задачі.** `_bg()` створює задачу в `PROC_JOBS` з прогресом, етапом і кооперативним скасуванням (`/api/process/<id>`, `/api/process/<id>/cancel`). Розбір пісні має окрему чергу `/api/job`. Єдиного Task Manager для всіх типів задач ще немає (див. `ROADMAP.md`).
- **Важкі моделі** працюють в окремих Python-середовищах і процесах (`app/engine/sidecar.py`, `sidework.py`; середовища в `~/.cache/torch/inkbeat/envs`). Обмін даними — через файли й JSON у stdin/stdout. GPL-компоненти (Pedalboard для VST, Seed-VC) також ізольовані в окремих процесах.

## Інтерфейс і аудіорушій
- `app/ui` — ES-скрипти без збірки (≈39 тис. рядків), HTML і CSS. Порядок завантаження задає `index.html`.
- Аудіорушій працює у WebAudio (`dsp.js`, `plugins.js`, `mixing.js`, `sfui.js`, `editor.js`). Синтезатори, семплер multi-zone (SF2/SFZ-пакети), ефекти, шини, сайдчейн, автоматизація, offline-рендер (`renderMixQuick`, `buildOfflineGraph`) і заморожування доріжок.
- Модель стану: `S.B` (build.json проєкту), `S.mix` (mix.json — доріжки, кліпи, ефекти, шини, MIDI-партії `gens`). Undo/redo — знімки стану в пам'яті та знімки проєкту на диску.
- Локалізація: українські рядки в коді та словник `i18n_en.js` із перекладом фрагментів у DOM.

## Рушій аранжувань `app/engine/arranger`
Дані: SongSpec (`contracts.py`, `SCHEMA_VERSION 1`, `ENGINE_VERSION 1.1.0`, PPQ 960, такти й тіки, валідація).
1. `prompt.parse` — темп, тональність, тривалість, розмір, енергія, складність, винятки, «приспів спочатку», «два дропи».
2. `engine.resolve` — профіль жанру (`profiles.py`, 37 профілів), seed, ключ (власний підпотік seed), розмір (2/4–7/4, 6/8, 12/8), «Здивуй мене».
3. `engine.plan` — варіант форми (`FORM_VARIANTS`, власний підпотік seed), `form.plan_form`, гармонія (`harmony.build_chords` + `vary`).
4. `engine.compose` — партії (`parts.py`): барабани (`grooves.lanes` + `mutate`), бас, акорди, пад, арпеджіо, мелодія з мотивами, контрмелодія, FX; події аранжування (`_events`); людське виконання (`humanize`). Складні розміри — через віртуальний метр і трійкове відображення часу.
5. `engine.generate` → треки з інструментами, ефектами (`mixplan.chain`), автоматизацією, шинами й мастер-ланцюгом; `quality_report`.
6. `engine.generate_best` — кілька кандидатів, оцінка (`novelty.score`: хук, контур енергії, новизна щодо локальної історії) і вибір найкращого.
7. `adapter.commit` — нативний проєкт InkBeat (`build.json`, `mix.json`, аналіз акордів і секцій, `arrange/spec_v1.json`); інструменти з пакетів звуків або вбудованої бібліотеки.
8. У браузері після відкриття: вирівнювання гучності, підгонка тембру й мастеринг під жанр (`arranger.js`).

## Дані на диску
- Проєкти: `Документи/InkBeat Projects/<pid>` (`project.json`, `build.json`, `mix.json`, `stems/`, `samples/`, `cache/`, `export/`, знімки історії).
- Бібліотека й пакети звуків: `InkBeat Projects/_library`.
- Налаштування, журнали, тимчасові файли оновлення, історія ідей арранжувальника: `~/.inkbeat`.
- Моделі: `~/.cache/torch/inkbeat`.
- Встановлення на Windows: `%LOCALAPPDATA%\Programs\InkBeat` (вбудований Python у `runtime`).

## Встановлення й оновлення
- Інсталятор NSIS (`installer/setup.nsi`) + `bootstrap.ps1`: WebView2, VC++, власний Python, пакети, за вибором — модуль розбору.
- Оновлення: `app/engine/updater.py` читає `update.json` і релізи GitHub (`inkbeatstudio/InkBeat_studio`), завантажує архів оновлення (`tools/make_update_zip.py`) і застосовує його через staging. Цей механізм зберігається без змін.

## Цільова архітектура
Нативне ядро рендеру: `native/` (C++20, CMake) → CLI `inkbeat-render`; міст `app/engine/native_render.py`; план рендеру будує `app/ui/native.js`. Див. `docs/NATIVE_MIGRATION.md`: нативне C++-ядро (проєкт, команди, аудіограф, DSP, MIDI, рендер) з поетапним перенесенням і тестами паритету; Python лишається для моделей в ізольованих worker-процесах.
