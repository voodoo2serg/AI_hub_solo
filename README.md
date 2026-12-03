# Соло-PR AI Hub

Основа разработки глобального ИИ-ассистента системы. **Backlog v1.1: 72 задачи**, переработан по аудиту. Приложение пока не реализовано, проверки сервисов и gate не выполнены.

- [План поставки G0–G5](docs/RELEASE_PLAN.md)
- [Реальные карточки GitHub по AIH-ID](docs/GITHUB_ISSUES.md)
- [Все тикеты и порядок работ](docs/backlog/README.md)
- [Архитектура и владельцы данных](docs/ARCHITECTURE.md)
- [Как начать разработку](docs/IMPLEMENTATION_GUIDE.md)
- [Решения владельца](docs/OWNER_DECISIONS.md)
- [Матрица приёмки](docs/ACCEPTANCE.md)
- [Граф зависимостей](docs/DEPENDENCIES.md)
- [Правила evidence](docs/EVIDENCE_PROTOCOL.md)
- [Исходный аудит](docs/source/AUDIT_AND_RELEASE_PLAN.md) и [ТЗ v1.0](docs/source/Solo-Pr_AI_Hub_TZ_v1.0.txt)
- [Структурированный backlog](docs/backlog/tickets.json), [карточки GitHub](https://github.com/voodoo2serg/AI_hub_solo/issues)

Первый результат — работающий локальный Copilot; затем память/контекст/модели и простой Builder. Пилот G4 не заменяет промышленный выпуск G5. Граф — порядок зависимостей, не календарный срок. Старые AIH-ID сохранены, дубликаты задач не создаются.

## G0

[Результат G0 и ограничения](docs/g0/README.md) — IN_REVIEW. Подтверждения и безопасный тестовый фундамент подготовлены; G1 ещё не начат.

## Проверка основы

Python 3.10+ без сторонних библиотек:

```sh
python scripts/render_plan.py
python scripts/validate_plan.py
python -B -m unittest discover -s tests/g0 -v
python scripts/validate_g0.py
```

Секреты и реальные клиентские данные в этот публичный репозиторий не помещать. Платные модели и внешняя обработка выключены до отдельных решений. Изменения проходят PR; merge выполняет владелец вручную.
