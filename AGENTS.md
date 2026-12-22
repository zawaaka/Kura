# Kura: карта проекта для ИИ
Десктоп для Windows: анализ и очистка диска. Python 3.12+, pywebview, чистый JS + Tailwind CDN.

## Файлы
- main.py: только окно
- backend/api.py: мост JS -> Python
- backend/updater.py: автообновление из GitHub Releases (VERSION здесь)
- backend/paths.py: RESOURCE_DIR (frontend), DATA_DIR (config.json, кэш)
- frontend/js/update.js: плашка обновления; build.bat: сборка Kura.exe
- backend/config.py: настройки ИИ в config.json (секрет: не коммитить)
- backend/ai_helper.py: сводка о папке и запрос к ИИ (только stdlib)
- backend/scanner.py: обход дисков, дерево размеров
- backend/cache.py: сохранение прошлого сканирования
- backend/mft.py: быстрый скан NTFS (админ)
- backend/safety.py: метки safe / warn / system
- backend/cleaner.py: удаление в Корзину (send2trash)
- backend/tree.py: обновление дерева после удаления
- backend/duplicates.py: поиск дубликатов (размер -> быстрый хэш -> SHA-256)
- frontend/index.html: разметка и стили
- frontend/js/utils.js: $, esc, size, toast
- frontend/js/overview.js: вкладка «Обзор»
- frontend/js/treemap.js: вкладка «Карта»
- frontend/js/duplicates.js: вкладка «Дубликаты»
- frontend/js/ai.js: карточка ответа ИИ
- frontend/js/settings.js: вкладка «Настройки»
- frontend/js/app.js: состояние, вкладки, события (подключается последним)
- bench.py: замер скорости; start.bat: запуск

## Контракты
- api: drives, scan(root), cancel, status, cached(root), tree(path), results, folder(path), reveal(path), trash(paths)
- dup_start(root, min_mb=10) -> bool, dup_cancel(), dup_status(), dup_results()
- dup_status -> {running, text, progress: 0..1|null, root, cancelled, error} | null
- dup_results -> [{hash, size, wasted, files:[{path, name, mtime, program, auto}]}] | null (идёт поиск); первый файл: оригинал (временные и .tmp в конце, затем по mtime), auto: галочка по умолчанию, удалённые и изменённые отсеяны
- get_config -> {ai_base_url, ai_api_key, ai_model}; save_config(data) -> {ok, config} | {ok, error}
- ask_ai(path) -> {ok, path, verdict: safe|caution|danger, app, summary, recommended_action: clean_contents|trash_folder|keep} | {ok: false, error}
- clean_contents(path) -> как trash; папка остаётся на месте
- trash и clean_contents не работают во время сканирования и поиска дубликатов
- trash -> {deleted:[path], freed, errors:[{path, error}]}; у safe-папок удаляется только содержимое
- folder -> {path, size, children:[{path, name, size, count, safety}]}

- check_update() -> {ok, new, version, auto, url, page}; install_update(url) -> {ok, msg}; open_release(page) -> bool

## Правила
- Новая функция = новый модуль; файл держать до ~200 строк
- JS без import: обычные <script>, общие глобальные переменные
- Имена файлов в HTML только через esc()
- Удаление только через send2trash
- Ответ ИИ только подсказка: он не отменяет safety и confirm
- Приватные атрибуты Api начинать с "_"

## План
окно, .exe

Для задачи давай ИИ этот файл и только те модули, которые меняются.
