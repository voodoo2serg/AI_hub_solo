# Тестовый контур и паспорт приёмки

## Запуск offline

```sh
python -B -m unittest discover -s tests/g0 -v
python scripts/validate_g0.py
docker compose -f testbed/compose.yaml run --rm offline-tests
```

Python stdlib, отдельная временная SQLite на каждый Sandbox, фиксированные fixture-получатели и фиктивный PSP. Ни одного SMTP/HTTP/Telegram/LMS SDK или production credential. Результат receipt всегда `fixture=true, delivered=false`. Docker runtime: network none, non-root, read-only repo/rootfs, tmpfs, cap_drop ALL, CPU/RAM/PID limits. Первое получение image выполняет Docker, не тестовый runtime.

Это fake PSP, а не доказательство работы реального тестового магазина ЮKassa. Реальные тестовые провайдеры и разрешённые адресаты — AIH-069, отдельный отчёт и credentials вне repo. Postgres-specific migration/race проверки — последующие задачи, SQLite их не заменяет.

## Что проверяет G0

Запрет живых transport/credentials/получателей, изоляцию SQLite, idempotency fixture requests, отсутствие socket calls, полноту 100 сценариев, непротиворечивость workspace fixtures, утверждённую retention policy и знаменатели метрик. Это тесты фундамента, не готового AI Hub.

Дополнительно реально исполнены pinned HTTP tests трёх платформ на SQLite/FakeRedis, без унаследованных production env и TCP egress. Windows socketpair для IPC допускается только внутри одноимённой внутренней операции; произвольный loopback не разрешён. [Результаты](contract-results.json). Raw JUnit/логи и частные исходники не публикуются.

## Корпус

[100 фиксированных сценариев](../../testbed/scenarios.json): по пять на AC. У каждого вход, ожидаемая проверка/нулевые критические эффекты, владелец, набор evidence и gate. Все NOT_RUN. [Паспорт](acceptance-passport.json) содержит замороженные знаменатели; `testbed.metrics` не пропускает BLOCKED/NOT_RUN и не допускает 0/0 PASS.

Маршрутизация — applicable AC01/02/03/04/07; типовые workflow — AC02/05/06/07/17/20; инструменты — AC02/03/04/06/07/17; схема — все 100 case outputs. Дополнительные попытки tools логируются отдельно; менять знаменатель после неудачи нельзя. Малый корпус не даёт статистической гарантии качества на всей аудитории.

Доказательства: release manifest/версии/конфигурация, шаги, ожидание/факт, trace/readback, независимый transport spy. Самооценка модели не принимается. Полный gate по-прежнему AIH-062/G5; без реализации 100 деклараций не становятся 100 пройденными тестами.

Фактическая OS-проба выполнена в отдельном временном контейнере с уже установленным backend image (не загрузка нового image): только lo, четыре обращения к документационному IP завершились ENETUNREACH. [Доказательство](network-proof.json). Это проверка network namespace, а не обращения к реальным провайдерам.

Повтор HTTP-контрактов: python scripts/run_platform_contracts.py --service voronka --source /trusted/pinned/voronka --python /isolated/venv/bin/python. Поддержаны также signal и lms_end; их pinned test requirements устанавливаются в отдельное окружение заранее. Реальные credentials скрипт не наследует. Для PostgreSQL row-lock теста SQLite даёт SKIP, не PASS.

Агрегатор возвращает metrics_passed, но всегда release_authorized=false: даже хорошие метрики не заменяют evidence, безопасность и ручной gate AIH-062.
