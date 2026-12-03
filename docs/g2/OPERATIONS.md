# Подготовка локального пилота G1/G2

Это инструкция будущей выкладки, не подтверждение её выполнения.

1. Зафиксировать merge commits четырёх PR; сохранить резервную копию Hub PostgreSQL, keyring и operator-owned конфигурации. Не передавать эти данные модели или в GitHub.
2. Запустить `scripts/prepare_g2.py`. Существующие файлы/ключи не перезаписываются. Проверить owner UID 10001, mode 0600; keyring должен включать старые ключи до окончания миграции всех зашифрованных объектов.
3. Оставить `flags.enabled=false` и нативные `AI_HUB_ENABLED=0`. Пустые bindings и aliases не дают доступ. Сопоставление service/scope → workspace задаёт оператор; оно не выводится из email или имени проекта.
4. Мигратор имеет отдельную роль и URL. Runtime не получает migrator URL и не имеет DDL/DELETE/UPDATE immutable history. Выполнить `python -m hub.migrate`; повторный запуск допустим. `g1_0001` обновляется добавлением таблиц без переписывания сообщений; неизвестная версия останавливает запуск.
5. Для MinIO создать **отдельный private bucket и dedicated credential**, не использовать действующий media root. Prefix объектов: `hub/<sha256(workspace)>/`. Роль допускает PutObject/GetObject только внутри нужного prefix и ListBucket только с этим prefix для безопасной проверки. Запретить anonymous/public policy; не выдавать браузеру object-store credentials.
6. Endpoint MinIO фиксирует сервер: `HUB_MINIO_URL`, порт 9000, только разрешённые контейнерные имена/loopback. Bucket — `HUB_MINIO_BUCKET` (default solo-ai-hub). Credentials сохраняются через защищённые настройки либо отдельный `HUB_STORAGE_CREDENTIALS_FILE` с access_key/secret_key/bucket. Сервис сначала шифрует AES-256-GCM, затем пишет объект; AAD связывает workspace, file UUID и hash.
7. Подключить поддерживаемый ClamAV с актуальными базами: `HUB_CLAMD_HOST`, внутренний порт 3310. Без него файл остаётся STAGED, опасный — QUARANTINED. Нельзя обходить проверку присвоением READY. Extractor имеет лимиты времени/памяти, не наследует application secrets.
8. В существующей RAGA создать отдельный synthetic project с `created_by_type=ai_hub_synthetic` и ApiClient со scopes ровно `hub:projection` и `project:<uuid>`. Глобальный RAGA_SERVICE_TOKEN, wildcard или реальный рабочий проект не подходят. `RAGA_HUB_BINDINGS_FILE` задаёт workspace → synthetic project UUID. Выполнить штатную миграцию RAGA 046.
9. В Hub: фиксированный `HUB_RAGA_URL` (raga-backend:8000), dedicated token через настройки или `HUB_RAGA_CREDENTIALS_FILE` (workspace → token). Никаких внешних embedding providers. Опубликованный материал становится ACTIVE только после ack; при недоступности RAGA он PENDING.
10. Добавлять необходимые Docker networks к Hub/нужным адаптерам **с сохранением действующих сетей**. Compose не подключает рабочие сети автоматически. DB/Ollama/MinIO/ClamAV не публиковать наружу.
11. `HUB_SCOPE_ALIASES_FILE` содержит список списков точных scopes, например `[["signal:<brand>","voronka:<project>"]]`. Это явное признание эквивалентной области. Все scopes должны иметь один workspace в bindings. Default []: другие проекты не видны, даже внутри общего workspace.
12. Оставить model digest из G0, единственный local model, paid/external=false, budget=0. Включение только сотрудникам после отдельных проверок flags/bindings/ACL и резервной копии. Рабочие данные и слушатели не включаются этой поставкой.

## Отключение и совместимость

Сначала flags.enabled=false, затем AI_HUB_ENABLED=0 у нативных сервисов. Штатные CRM/Signal работают независимо.

При необходимости совместимости с G1 завершить или отменить все задания и выполнить `python -m hub.migrate rollback-g1`. Команда откажет при включённом флаге/незавершённых заданиях. Меняется только compatibility marker; новые таблицы и история не удаляются. После перехода на проверенную G1 версию хранить G2 DB/keyring snapshot. Повторный upgrade восстанавливает marker g2_0002. Downgrade RAGA 046 также не уничтожает историю.

Это не автоматический откат отправленных писем/платежей: бизнес-инструменты в этом профиле отсутствуют. Все данные Hub хранятся до запроса удаления; очистка по сроку не запланирована.
