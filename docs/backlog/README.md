# Backlog v1.1

72 уникальных AIH-ID. Статусы задач: DONE: 5, IN_PROGRESS: 44, IN_REVIEW: 2, TODO: 21. Функциональные AC остаются NOT_RUN до реализации. Приоритеты не запрещают параллельную работу; включение определяется зависимостями и gate.

[План выпуска](../RELEASE_PLAN.md) · [Результат G0](../g0/README.md) · [Интерактивный индекс](index.html) · [JSON](tickets.json) · [Матрица AC](../ACCEPTANCE.md)

## G0 — Архитектура и тестовый контур

Подтверждённая карта, контракты и ресурсы. Без новой рабочей нагрузки.

Статус gate: DONE.

| Тикет | Задача | Приоритет | Статус | Зависимости |
|---|---|---|---|---|
| [AIH-001](issues/AIH-001.md) | Зафиксировать фактическую архитектуру и версии | P0 | DONE | — |
| [AIH-002](issues/AIH-002.md) | Проверить реальные операции и события сервисов | P0 | DONE | [AIH-001](issues/AIH-001.md) |
| [AIH-003](issues/AIH-003.md) | Проверить мощности и выбрать размещение | P0 | DONE | [AIH-001](issues/AIH-001.md) |
| [AIH-004](issues/AIH-004.md) | Утвердить границы данных, рабочие пространства и решения владельца | P0 | DONE | [AIH-001](issues/AIH-001.md), [AIH-002](issues/AIH-002.md) |
| [AIH-005](issues/AIH-005.md) | Подготовить тестовый контур и паспорт приёмки | P0 | DONE | [AIH-002](issues/AIH-002.md), [AIH-004](issues/AIH-004.md) |

## G1 — Первый живой Copilot

Синтетические данные и локальная модель; без внешних API и бизнес-эффектов.

Статус gate: IN_PROGRESS.

| Тикет | Задача | Приоритет | Статус | Зависимости |
|---|---|---|---|---|
| [AIH-006](issues/AIH-006.md) | Создать модульный сервис AI Hub API и worker | P0 | IN_PROGRESS | [AIH-001](issues/AIH-001.md), [AIH-003](issues/AIH-003.md), [AIH-004](issues/AIH-004.md) |
| [AIH-007](issues/AIH-007.md) | Реализовать вход и делегирование прав ассистента | P0 | IN_PROGRESS | [AIH-004](issues/AIH-004.md), [AIH-006](issues/AIH-006.md) |
| [AIH-008](issues/AIH-008.md) | Создать версионируемую модель данных Hub | P0 | IN_PROGRESS | [AIH-004](issues/AIH-004.md), [AIH-006](issues/AIH-006.md) |
| [AIH-009](issues/AIH-009.md) | Подключить изолированное хранение вложений | P0 | IN_PROGRESS | [AIH-008](issues/AIH-008.md) |
| [AIH-010](issues/AIH-010.md) | Сохранять переписку и выдавать поток статусов | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-008](issues/AIH-008.md), [AIH-009](issues/AIH-009.md) |
| [AIH-011](issues/AIH-011.md) | Создать устойчивые задания и транзакционный outbox | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-008](issues/AIH-008.md) |
| [AIH-013](issues/AIH-013.md) | Сделать независимое отключение и безопасный отказ | P0 | IN_PROGRESS | [AIH-006](issues/AIH-006.md), [AIH-011](issues/AIH-011.md) |
| [AIH-014](issues/AIH-014.md) | Реализовать адаптеры моделей и безопасные подключения | P0 | IN_PROGRESS | [AIH-002](issues/AIH-002.md), [AIH-006](issues/AIH-006.md), [AIH-007](issues/AIH-007.md) |
| [AIH-015](issues/AIH-015.md) | Создать актуальный каталог моделей | P0 | IN_PROGRESS | [AIH-003](issues/AIH-003.md), [AIH-014](issues/AIH-014.md) |
| [AIH-016](issues/AIH-016.md) | Фильтровать контекст до отправки внешней модели | P0 | IN_PROGRESS | [AIH-004](issues/AIH-004.md), [AIH-007](issues/AIH-007.md), [AIH-009](issues/AIH-009.md), [AIH-014](issues/AIH-014.md) |
| [AIH-017](issues/AIH-017.md) | Резервировать расходы без превышения бюджета | P0 | IN_PROGRESS | [AIH-008](issues/AIH-008.md), [AIH-014](issues/AIH-014.md), [AIH-015](issues/AIH-015.md), [AIH-016](issues/AIH-016.md) |
| [AIH-027](issues/AIH-027.md) | Исполнять обязательные правила кодом | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-008](issues/AIH-008.md), [AIH-016](issues/AIH-016.md) |
| [AIH-030](issues/AIH-030.md) | Создать реестры действий и навигации по версии выпуска | P0 | IN_PROGRESS | [AIH-002](issues/AIH-002.md), [AIH-006](issues/AIH-006.md) |
| [AIH-045](issues/AIH-045.md) | Создать общий Copilot UI для разных приложений | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-010](issues/AIH-010.md), [AIH-013](issues/AIH-013.md) |
| [AIH-046](issues/AIH-046.md) | Встроить Copilot сначала в Signal и CRM/Voronka | P0 | IN_PROGRESS | [AIH-030](issues/AIH-030.md), [AIH-045](issues/AIH-045.md) |
| [AIH-064](issues/AIH-064.md) | Поставить первый локальный Copilot оператору | P0 | IN_REVIEW | [AIH-005](issues/AIH-005.md), [AIH-010](issues/AIH-010.md), [AIH-013](issues/AIH-013.md), [AIH-014](issues/AIH-014.md), [AIH-015](issues/AIH-015.md), [AIH-016](issues/AIH-016.md), [AIH-017](issues/AIH-017.md), [AIH-027](issues/AIH-027.md), [AIH-045](issues/AIH-045.md), [AIH-046](issues/AIH-046.md) |

## G2 — Интеллектуальное ядро и контроль

Память, RAGA, маршрутизация и контроль. Реальные/внешние данные и расходы только по решениям владельца.

Статус gate: IN_PROGRESS.

| Тикет | Задача | Приоритет | Статус | Зависимости |
|---|---|---|---|---|
| [AIH-012](issues/AIH-012.md) | Ввести общий аудит, события и наблюдаемость | P0 | IN_PROGRESS | [AIH-008](issues/AIH-008.md), [AIH-011](issues/AIH-011.md) |
| [AIH-018](issues/AIH-018.md) | Собирать контекст C1–C7 с доказуемыми источниками | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-008](issues/AIH-008.md), [AIH-010](issues/AIH-010.md), [AIH-016](issues/AIH-016.md), [AIH-024](issues/AIH-024.md), [AIH-026](issues/AIH-026.md), [AIH-027](issues/AIH-027.md) |
| [AIH-019](issues/AIH-019.md) | Контролировать окно и переполнение контекста | P0 | IN_PROGRESS | [AIH-015](issues/AIH-015.md), [AIH-018](issues/AIH-018.md) |
| [AIH-020](issues/AIH-020.md) | Маршрутизировать модели и продолжать задачу после смены | P0 | IN_PROGRESS | [AIH-013](issues/AIH-013.md), [AIH-014](issues/AIH-014.md), [AIH-015](issues/AIH-015.md), [AIH-016](issues/AIH-016.md), [AIH-017](issues/AIH-017.md), [AIH-018](issues/AIH-018.md), [AIH-019](issues/AIH-019.md) |
| [AIH-021](issues/AIH-021.md) | Создавать проверяемые резюме переписки | P0 | IN_PROGRESS | [AIH-010](issues/AIH-010.md), [AIH-018](issues/AIH-018.md), [AIH-019](issues/AIH-019.md) |
| [AIH-022](issues/AIH-022.md) | Реализовать серверную память и управляемые проекции | P0 | IN_PROGRESS | [AIH-004](issues/AIH-004.md), [AIH-008](issues/AIH-008.md), [AIH-021](issues/AIH-021.md), [AIH-027](issues/AIH-027.md) |
| [AIH-023](issues/AIH-023.md) | Сопоставить Knowledge Gateway с действующей RAGA | P0 | IN_PROGRESS | [AIH-002](issues/AIH-002.md), [AIH-004](issues/AIH-004.md), [AIH-007](issues/AIH-007.md) |
| [AIH-024](issues/AIH-024.md) | Реализовать индексирование, поиск и версионные источники | P0 | IN_PROGRESS | [AIH-009](issues/AIH-009.md), [AIH-023](issues/AIH-023.md) |
| [AIH-025](issues/AIH-025.md) | Сделать управление знаниями и импорт документации | P0 | IN_PROGRESS | [AIH-023](issues/AIH-023.md), [AIH-024](issues/AIH-024.md), [AIH-030](issues/AIH-030.md) |
| [AIH-026](issues/AIH-026.md) | Реализовать реестр и неизменяемые версии агентов | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-008](issues/AIH-008.md), [AIH-016](issues/AIH-016.md) |
| [AIH-028](issues/AIH-028.md) | Проверять ответ и план до исполнения | P0 | TODO | [AIH-015](issues/AIH-015.md), [AIH-027](issues/AIH-027.md), [AIH-030](issues/AIH-030.md) |
| [AIH-065](issues/AIH-065.md) | Соединить память, контекст, модели и исполнение общим runtime | P0 | IN_PROGRESS | [AIH-010](issues/AIH-010.md), [AIH-011](issues/AIH-011.md), [AIH-018](issues/AIH-018.md), [AIH-019](issues/AIH-019.md), [AIH-020](issues/AIH-020.md), [AIH-021](issues/AIH-021.md), [AIH-022](issues/AIH-022.md), [AIH-024](issues/AIH-024.md), [AIH-026](issues/AIH-026.md), [AIH-027](issues/AIH-027.md), [AIH-028](issues/AIH-028.md), [AIH-064](issues/AIH-064.md) |
| [AIH-066](issues/AIH-066.md) | Сделать отдельные настройки Hub | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-014](issues/AIH-014.md), [AIH-015](issues/AIH-015.md), [AIH-017](issues/AIH-017.md), [AIH-026](issues/AIH-026.md), [AIH-027](issues/AIH-027.md), [AIH-045](issues/AIH-045.md), [AIH-046](issues/AIH-046.md) |
| [AIH-067](issues/AIH-067.md) | Выделить Inspector и технический аудит | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-012](issues/AIH-012.md), [AIH-018](issues/AIH-018.md), [AIH-019](issues/AIH-019.md), [AIH-020](issues/AIH-020.md), [AIH-028](issues/AIH-028.md), [AIH-045](issues/AIH-045.md), [AIH-046](issues/AIH-046.md) |
| [AIH-068](issues/AIH-068.md) | Сделать утверждение и отзыв памяти в интерфейсе | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-022](issues/AIH-022.md), [AIH-024](issues/AIH-024.md), [AIH-025](issues/AIH-025.md), [AIH-027](issues/AIH-027.md), [AIH-045](issues/AIH-045.md), [AIH-046](issues/AIH-046.md) |

## G3 — Первый работающий Builder

Неактивная тестовая email-воронка. Рабочие рассылки не запускаются.

Статус gate: IN_PROGRESS.

| Тикет | Задача | Приоритет | Статус | Зависимости |
|---|---|---|---|---|
| [AIH-029](issues/AIH-029.md) | Согласовывать точный план и останавливать исполнение | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-011](issues/AIH-011.md), [AIH-027](issues/AIH-027.md), [AIH-028](issues/AIH-028.md) |
| [AIH-031](issues/AIH-031.md) | Сделать общий контракт адаптеров и безопасный вызов | P0 | IN_PROGRESS | [AIH-002](issues/AIH-002.md), [AIH-007](issues/AIH-007.md), [AIH-011](issues/AIH-011.md), [AIH-027](issues/AIH-027.md), [AIH-030](issues/AIH-030.md) |
| [AIH-033](issues/AIH-033.md) | Подключить существующий редактор и runtime воронок | P0 | IN_PROGRESS | [AIH-002](issues/AIH-002.md), [AIH-031](issues/AIH-031.md) |
| [AIH-034](issues/AIH-034.md) | Подключить шаблоны, доставку и переписку Signal | P0 | IN_PROGRESS | [AIH-002](issues/AIH-002.md), [AIH-031](issues/AIH-031.md) |
| [AIH-039](issues/AIH-039.md) | Превращать бизнес-запрос в проверяемый план | P0 | IN_PROGRESS | [AIH-018](issues/AIH-018.md), [AIH-020](issues/AIH-020.md), [AIH-026](issues/AIH-026.md), [AIH-028](issues/AIH-028.md), [AIH-030](issues/AIH-030.md), [AIH-031](issues/AIH-031.md), [AIH-065](issues/AIH-065.md) |
| [AIH-040](issues/AIH-040.md) | Проверять WorkflowSpec и компилировать реальный граф | P0 | IN_PROGRESS | [AIH-033](issues/AIH-033.md), [AIH-039](issues/AIH-039.md) |
| [AIH-041](issues/AIH-041.md) | Выполнять симуляцию без рабочих эффектов | P0 | IN_PROGRESS | [AIH-005](issues/AIH-005.md), [AIH-011](issues/AIH-011.md), [AIH-031](issues/AIH-031.md), [AIH-040](issues/AIH-040.md) |
| [AIH-042](issues/AIH-042.md) | Исполнять план, проверять эффект и компенсировать | P0 | IN_PROGRESS | [AIH-011](issues/AIH-011.md), [AIH-029](issues/AIH-029.md), [AIH-031](issues/AIH-031.md), [AIH-040](issues/AIH-040.md), [AIH-041](issues/AIH-041.md) |
| [AIH-047](issues/AIH-047.md) | Сделать рабочий экран задач и согласований | P0 | IN_PROGRESS | [AIH-010](issues/AIH-010.md), [AIH-011](issues/AIH-011.md), [AIH-012](issues/AIH-012.md), [AIH-029](issues/AIH-029.md), [AIH-042](issues/AIH-042.md), [AIH-046](issues/AIH-046.md) |
| [AIH-072](issues/AIH-072.md) | Поставить первую простую email-воронку через Builder | P0 | IN_REVIEW | [AIH-033](issues/AIH-033.md), [AIH-034](issues/AIH-034.md), [AIH-039](issues/AIH-039.md), [AIH-040](issues/AIH-040.md), [AIH-041](issues/AIH-041.md), [AIH-042](issues/AIH-042.md), [AIH-047](issues/AIH-047.md), [AIH-064](issues/AIH-064.md), [AIH-065](issues/AIH-065.md) |

## G4 — Закрытый пилот

Реальные разрешённые тестовые подключения с evidence; нет заявления о полном AI_DIALOG/P1. Решение владельца 04.12.2026: реальные сквозные пробы после разработки G5 и деплоя; до этого gate не закрывается.

Статус gate: IN_PROGRESS.

| Тикет | Задача | Приоритет | Статус | Зависимости |
|---|---|---|---|---|
| [AIH-032](issues/AIH-032.md) | Подключить CRM, согласия и единую доску обращений | P0 | TODO | [AIH-002](issues/AIH-002.md), [AIH-031](issues/AIH-031.md) |
| [AIH-035](issues/AIH-035.md) | Подключить каталог, оплату и подтверждённые события | P0 | TODO | [AIH-002](issues/AIH-002.md), [AIH-031](issues/AIH-031.md), [AIH-032](issues/AIH-032.md) |
| [AIH-036](issues/AIH-036.md) | Подключить LMS, продукты курсов и сертификаты | P0 | TODO | [AIH-031](issues/AIH-031.md), [AIH-035](issues/AIH-035.md) |
| [AIH-037](issues/AIH-037.md) | Подключить диагностику Telegram, SMTP и webhook | P0 | TODO | [AIH-031](issues/AIH-031.md), [AIH-034](issues/AIH-034.md) |
| [AIH-038](issues/AIH-038.md) | Дать диагностике ограниченные сведения о сервисах | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-012](issues/AIH-012.md), [AIH-031](issues/AIH-031.md) |
| [AIH-043](issues/AIH-043.md) | Публиковать и изменять процессы без поломки активных клиентов | P0 | TODO | [AIH-033](issues/AIH-033.md), [AIH-035](issues/AIH-035.md), [AIH-036](issues/AIH-036.md), [AIH-037](issues/AIH-037.md), [AIH-042](issues/AIH-042.md) |
| [AIH-044](issues/AIH-044.md) | Диагностировать ошибки и выполнять разрешённый ремонт | P0 | IN_PROGRESS | [AIH-032](issues/AIH-032.md), [AIH-033](issues/AIH-033.md), [AIH-034](issues/AIH-034.md), [AIH-035](issues/AIH-035.md), [AIH-036](issues/AIH-036.md), [AIH-037](issues/AIH-037.md), [AIH-038](issues/AIH-038.md), [AIH-042](issues/AIH-042.md) |
| [AIH-057](issues/AIH-057.md) | Запустить оценку качества и корпус сценариев | P0 | IN_PROGRESS | [AIH-005](issues/AIH-005.md), [AIH-020](issues/AIH-020.md), [AIH-024](issues/AIH-024.md), [AIH-028](issues/AIH-028.md), [AIH-040](issues/AIH-040.md), [AIH-044](issues/AIH-044.md), [AIH-065](issues/AIH-065.md), [AIH-072](issues/AIH-072.md) |
| [AIH-058](issues/AIH-058.md) | Проверить безопасность инструментов, данных и согласований | P0 | IN_PROGRESS | [AIH-007](issues/AIH-007.md), [AIH-016](issues/AIH-016.md), [AIH-017](issues/AIH-017.md), [AIH-027](issues/AIH-027.md), [AIH-028](issues/AIH-028.md), [AIH-029](issues/AIH-029.md), [AIH-031](issues/AIH-031.md) |
| [AIH-059](issues/AIH-059.md) | Пройти сквозной пилот P0 на сценарии курса | P0 | TODO | [AIH-043](issues/AIH-043.md), [AIH-044](issues/AIH-044.md), [AIH-047](issues/AIH-047.md), [AIH-057](issues/AIH-057.md), [AIH-058](issues/AIH-058.md), [AIH-065](issues/AIH-065.md), [AIH-066](issues/AIH-066.md), [AIH-067](issues/AIH-067.md), [AIH-068](issues/AIH-068.md), [AIH-069](issues/AIH-069.md), [AIH-072](issues/AIH-072.md) |
| [AIH-060](issues/AIH-060.md) | Настроить хранение, экспорт, удаление и восстановление | P0 | IN_PROGRESS | [AIH-004](issues/AIH-004.md), [AIH-008](issues/AIH-008.md), [AIH-009](issues/AIH-009.md), [AIH-010](issues/AIH-010.md), [AIH-021](issues/AIH-021.md), [AIH-022](issues/AIH-022.md), [AIH-024](issues/AIH-024.md) |
| [AIH-061](issues/AIH-061.md) | Подготовить эксплуатацию и включить внутренний пилот | P0 | IN_PROGRESS | [AIH-003](issues/AIH-003.md), [AIH-012](issues/AIH-012.md), [AIH-013](issues/AIH-013.md), [AIH-059](issues/AIH-059.md), [AIH-060](issues/AIH-060.md) |
| [AIH-069](issues/AIH-069.md) | Проверить реальные интеграции на развёрнутом тестовом контуре | P0 | TODO | [AIH-005](issues/AIH-005.md), [AIH-032](issues/AIH-032.md), [AIH-033](issues/AIH-033.md), [AIH-034](issues/AIH-034.md), [AIH-035](issues/AIH-035.md), [AIH-036](issues/AIH-036.md), [AIH-037](issues/AIH-037.md), [AIH-042](issues/AIH-042.md) |

## G5 — Полный промышленный выпуск

Все AC-01…20 на конечных версиях, включая миграцию и финальную безопасность. A5 опционален.

Статус gate: NOT_RUN.

| Тикет | Задача | Приоритет | Статус | Зависимости |
|---|---|---|---|---|
| [AIH-048](issues/AIH-048.md) | Запустить полноценную справку с проверенными переходами | P1 | TODO | [AIH-024](issues/AIH-024.md), [AIH-030](issues/AIH-030.md), [AIH-045](issues/AIH-045.md), [AIH-046](issues/AIH-046.md) |
| [AIH-049](issues/AIH-049.md) | Добавить Writer в редакторы Signal | P1 | TODO | [AIH-026](issues/AIH-026.md), [AIH-028](issues/AIH-028.md), [AIH-034](issues/AIH-034.md), [AIH-045](issues/AIH-045.md) |
| [AIH-050](issues/AIH-050.md) | Подключить рабочий узел AI_DIALOG | P1 | TODO | [AIH-013](issues/AIH-013.md), [AIH-020](issues/AIH-020.md), [AIH-026](issues/AIH-026.md), [AIH-033](issues/AIH-033.md), [AIH-034](issues/AIH-034.md), [AIH-042](issues/AIH-042.md) |
| [AIH-051](issues/AIH-051.md) | Сделать цели диалога и коммерческие ограничения | P1 | TODO | [AIH-016](issues/AIH-016.md), [AIH-027](issues/AIH-027.md), [AIH-032](issues/AIH-032.md), [AIH-035](issues/AIH-035.md), [AIH-036](issues/AIH-036.md), [AIH-050](issues/AIH-050.md) |
| [AIH-052](issues/AIH-052.md) | Дать человеку перехват диалога через существующую доску | P1 | TODO | [AIH-011](issues/AIH-011.md), [AIH-029](issues/AIH-029.md), [AIH-032](issues/AIH-032.md), [AIH-034](issues/AIH-034.md), [AIH-050](issues/AIH-050.md) |
| [AIH-053](issues/AIH-053.md) | Сделать конструктор агентов без программирования | P1 | TODO | [AIH-022](issues/AIH-022.md), [AIH-025](issues/AIH-025.md), [AIH-026](issues/AIH-026.md), [AIH-027](issues/AIH-027.md), [AIH-029](issues/AIH-029.md), [AIH-047](issues/AIH-047.md), [AIH-066](issues/AIH-066.md), [AIH-068](issues/AIH-068.md) |
| [AIH-054](issues/AIH-054.md) | Встроить помощника в сайт, LMS и интерфейс OpenOlat | P1 | TODO | [AIH-045](issues/AIH-045.md), [AIH-048](issues/AIH-048.md), [AIH-049](issues/AIH-049.md) |
| [AIH-055](issues/AIH-055.md) | Подключить MCP и расширения через общие политики | P1 | TODO | [AIH-007](issues/AIH-007.md), [AIH-016](issues/AIH-016.md), [AIH-027](issues/AIH-027.md), [AIH-028](issues/AIH-028.md), [AIH-030](issues/AIH-030.md), [AIH-031](issues/AIH-031.md) |
| [AIH-056](issues/AIH-056.md) | Предусмотреть отдельного технического агента A5 | P1 / опция | TODO | [AIH-027](issues/AIH-027.md), [AIH-029](issues/AIH-029.md), [AIH-030](issues/AIH-030.md), [AIH-038](issues/AIH-038.md) |
| [AIH-062](issues/AIH-062.md) | Пройти полную промышленную приёмку P0 и P1 | P1 | TODO | [AIH-048](issues/AIH-048.md), [AIH-049](issues/AIH-049.md), [AIH-050](issues/AIH-050.md), [AIH-051](issues/AIH-051.md), [AIH-052](issues/AIH-052.md), [AIH-053](issues/AIH-053.md), [AIH-054](issues/AIH-054.md), [AIH-055](issues/AIH-055.md), [AIH-057](issues/AIH-057.md), [AIH-058](issues/AIH-058.md), [AIH-059](issues/AIH-059.md), [AIH-060](issues/AIH-060.md), [AIH-061](issues/AIH-061.md), [AIH-063](issues/AIH-063.md), [AIH-069](issues/AIH-069.md), [AIH-070](issues/AIH-070.md), [AIH-071](issues/AIH-071.md) |
| [AIH-063](issues/AIH-063.md) | Зафиксировать минимальную архитектурную готовность внешних пространств | P1 | TODO | [AIH-004](issues/AIH-004.md), [AIH-007](issues/AIH-007.md), [AIH-008](issues/AIH-008.md), [AIH-030](issues/AIH-030.md) |
| [AIH-070](issues/AIH-070.md) | Перевести старые AI-runtime без двойных ответов | P1 | TODO | [AIH-013](issues/AIH-013.md), [AIH-034](issues/AIH-034.md), [AIH-036](issues/AIH-036.md), [AIH-050](issues/AIH-050.md), [AIH-052](issues/AIH-052.md), [AIH-065](issues/AIH-065.md), [AIH-069](issues/AIH-069.md) |
| [AIH-071](issues/AIH-071.md) | Пройти финальную негативную регрессию промышленного выпуска | P1 | TODO | [AIH-048](issues/AIH-048.md), [AIH-049](issues/AIH-049.md), [AIH-050](issues/AIH-050.md), [AIH-051](issues/AIH-051.md), [AIH-052](issues/AIH-052.md), [AIH-053](issues/AIH-053.md), [AIH-054](issues/AIH-054.md), [AIH-055](issues/AIH-055.md), [AIH-058](issues/AIH-058.md), [AIH-061](issues/AIH-061.md), [AIH-063](issues/AIH-063.md), [AIH-066](issues/AIH-066.md), [AIH-067](issues/AIH-067.md), [AIH-068](issues/AIH-068.md), [AIH-070](issues/AIH-070.md) |
