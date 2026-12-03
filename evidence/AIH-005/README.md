# AIH-005 — evidence G0

Задача: IN_REVIEW; ручная приёмка не завершена. Исполнитель: Codex.

| Критерий | Результат | Evidence |
|---|---|---|
| Контур использует отдельные базы, fake-каналы, test PSP и разрешённые тестовые адреса; рабочих credentials нет | PASS — для объёма G0; ограничения явно указаны | [Отчёт](../../docs/g0/README.md) |
| Каждый AC-01…AC-20 имеет ответственный тест и условие включения в приёмку | PASS — для объёма G0; ограничения явно указаны | [Отчёт](../../docs/g0/README.md) |
| Определены знаменатели метрик 98/95/99%, окружение и формат артефакта результата | PASS — для объёма G0; ограничения явно указаны | [Отчёт](../../docs/g0/README.md) |

Версии/окружение: [manifest](../../docs/g0/inventory.json). [Контракты](../../docs/g0/contract-results.json), [ресурсы](../../docs/g0/capacity-measurements.json).

Ни один production Hub AC не принят. RAGA positive ACL, live providers, PostgreSQL-specific tests, offsite restore и качество полной модели не объявляются проверенными. Объём source/schema/fixture/live различается в матрице контрактов.
