# Соло-PR AI Hub

Основа разработки глобального ИИ-ассистента системы. **Backlog v1.1: 72 задачи**, переработан по аудиту. Поставки G0–G4 приняты ручным merge; их широкие gates остаются отдельными задачами. Широкие gates остаются IN_PROGRESS.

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

[Результат G0 и ограничения](docs/g0/README.md) — принят владельцем, PR №74 merged.

## G1/G2

[Текущая поставка и ограничения](docs/g2/README.md) · [Инструкция сотруднику](docs/g2/USER_GUIDE.md) · [Подготовка и откат](docs/g2/OPERATIONS.md) · [Evidence](docs/g2/evidence.json).

Один Hub API/worker и нативные BFF CRM/Signal. Версии настроек/памяти/помощников, encrypted private MinIO файлы, существующая RAGA, общий context/runtime и read-only DAG. Только staff/synthetic/local L1, без внешних моделей и бизнес-эффектов. Это описание исторического пакета; актуальный выложенный срез приведён ниже.

Проверки runtime: `python -B -m unittest discover -s tests/g1 -v` и `python -B -m unittest discover -s tests/g2 -v`. Locked зависимости — requirements.txt; подготовка — scripts/prepare_g2.py. Полные функциональные AC-01…20 ещё не закрыты.

## Проверка основы

Python 3.10+ без сторонних библиотек:

```sh
python scripts/render_plan.py
python scripts/validate_plan.py
python -B -m unittest discover -s tests/g0 -v
python scripts/validate_g0.py
```

Секреты и реальные клиентские данные в этот публичный репозиторий не помещать. Платные модели и внешняя обработка выключены до отдельных решений. Изменения проходят PR; merge выполняет владелец вручную.

## G3 — тестовый Builder

[Результат и границы](docs/g3/README.md) · [Инструкция оператору](docs/g3/USER_GUIDE.md) · [Развёртывание](docs/g3/OPERATIONS.md) · [Evidence](docs/g3/evidence.json).

Обычный запрос → 1–3 черновика писем → правки → изолированная симуляция → точное согласование → реальные неактивные объекты CRM/Signal. Общий Runtime и память, native idempotency/readback, защита от активации. Только staff/synthetic/local L1, без отправок и продаж; рабочий автопилот этим контрактом не включается. Подготовка: scripts/prepare_g3.py; тесты: tests/g3.

## G4 — проверка системы

[Что реализовано и что осталось](docs/g4/README.md) · [Инструкция оператору](docs/g4/USER_GUIDE.md) · [Эксплуатация](docs/g4/OPERATIONS.md) · [Evidence](docs/g4/evidence.json).

Read-only диагностика, сохранённые отчёты, scoped native lookup и фиксированный корпус 100 сценариев. Реальный сквозной пилот перенесён владельцем после разработки G5 и согласованной выкладки. Промышленный gate остаётся NOT_RUN. Автоматический поднабор: python tools/evaluate_g4.py; отдельный PostgreSQL job проверяет миграцию и insert-only права.


## Актуальный срез 04.12.2026
Hub46ef3c41, SIGNALaa4ab80d и CRМb4edcc9d выложены на VPS. Работает локальная Llama3B и выбор1B/3B в staff/synthetic контуре. OpenRouter-код и отдельный закрытый выход установлены, но облачный маршрут выключен из-за403. Реальные действия Builder не подключены; G5#79 остаётся открытым, полный сквозной production-пилот не пройден.

## Агенты организации — проект правил
[Устройство и48 правил](docs/agents/OPERATING_MODEL.md) · [Факты и границы](docs/agents/CURRENT_STATE.md) · [Каталог функций](docs/agents/capabilities.json) · [Политика](docs/agents/policy.json) · [14 задач](docs/agents/IMPLEMENTATION.md) · [36 сценариев](docs/agents/TEST_PLAN.md).

Это документация будущей разработки. Человек предоставляет базу и тексты, помощник проверяет готовность и собирает план, исполнение опирается на реальные native-функции и одно ограниченное подтверждение. Эти документы не включают рассылки, не расширяют старый g3-inactive-email-1 и не разрешают реальные клиентские данные в текущем synthetic Hub.
