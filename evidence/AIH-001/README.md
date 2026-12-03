# AIH-001 — evidence G0

Задача: IN_REVIEW; ручная приёмка не завершена. Исполнитель: Codex.

| Критерий | Результат | Evidence |
|---|---|---|
| Для каждого сервиса записаны commit, URL, владелец данных и способ проверки | PASS — для объёма G0; ограничения явно указаны | [Отчёт](../../docs/g0/README.md) |
| CRM, каталог, платежи и бизнес-воронки привязаны к voronka; RAGA — к RAG_for_AI | PASS — для объёма G0; ограничения явно указаны | [Отчёт](../../docs/g0/README.md) |
| Отмечены устаревшие локальные данные, неподтверждённые API и реальные ограничения; секреты не попали в отчёт | PASS — для объёма G0; ограничения явно указаны | [Отчёт](../../docs/g0/README.md) |

Версии/окружение: [manifest](../../docs/g0/inventory.json). [Контракты](../../docs/g0/contract-results.json), [ресурсы](../../docs/g0/capacity-measurements.json).

Ни один production Hub AC не принят. RAGA positive ACL, live providers, PostgreSQL-specific tests, offsite restore и качество полной модели не объявляются проверенными. Объём source/schema/fixture/live различается в матрице контрактов.
