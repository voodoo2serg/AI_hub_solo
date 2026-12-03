# Фактическая архитектура G0

Наблюдение: 2026-12-03T07:44:54.835712+00:00. Методы: GitHub REST API, read-only SSH, curated docker inspect, git HEAD/status, SHA-256 entrypoint, HTTP OpenAPI/401; отдельные synthetic contract tests. Production env, секреты и клиентские таблицы не выгружались. Архивы частных репозиториев не копируются в этот публичный repo.

| Репозиторий | Main | Сервер | CI |
|---|---|---|---|
| AI_hub_solo | `d28bd0ecfed04ece345964aeff8e50990e254805` | не развёрнут | success |
| voronka | `98e65d8152e0e8da52689d810bee70254e22ed64` | совпадает, чистое дерево | success |
| signal | `96992c959c0c42e298bce4a9eb8262598d95470b` | совпадает, чистое дерево | success |
| solo_pr | `934c0f0c717c2d53348eddc20f50e4feee73dd70` | совпадает, чистое дерево | success |
| lms_end | `682151b6984a6898ef1d12ff6bfd497c510e15d5` | совпадает, чистое дерево | success |
| openolat-solo-pr | `247c96cd57ac716e28f9efb318c04bd134287fb3` | совпадает, чистое дерево | success |
| RAG_for_AI | `b31feb646d291eaee08e413ce9129c1008d62cba` | совпадает, чистое дерево | failure |

## Границы

CRM, каталог, платежи, согласия и runtime воронок — **voronka**, одна кодовая база. Signal владеет шаблонами и доставкой; текущий PDialog/llm_reply уже использует модели, но не является общим Hub. LMS adapter и OpenOlat управляют учебными правами и зачислением. Solo_pr — Next/React, runtime SQLite CMS. Signal web — vanilla JS; общий React-only SDK не подойдёт.

RAGA — **RAG_for_AI**: живой OpenAPI содержит search, knowledge, gateway и MCP. Существующий MCP каталог/шлюз надо адаптировать к политикам Hub, а не создавать неуправляемую копию. Hub не становится владельцем платёжных фактов или поисковой системой вместо RAGA.

## Хранилища и потоки

PostgreSQL CRM/Signal/LMS/RAGA раздельны; SQLite CMS остаётся собственностью сайта. Redis используется существующими workers; MinIO — медиа. Новому Hub нужны отдельные DB/роль, Redis namespace и область объектов. Выделенных Hub stores ещё нет.

Сайт → подписанная регистрация/анкета → CRM → durable outbox → Signal/LMS/сайт. Подтверждённая оплата → CRM ledger/order → entitlement job → LMS; письмо об оплате не должно ждать регистрации. Повтор и возврат — факты владельца, не вывод модели.

Keycloak issuer: https://auth.solo-pr.ru/realms/solo-pr; discovery проверен 200 для CRM/Signal/LMS. Issuer/sub — идентичность; окончательные права проекта/бренда/курса проверяет сервис. Служебные owner bridges и admin keys не являются инструментами модели.

## Риски и границы доказательства

- Пять выделенных приложений/модельных процессов не имеют memory caps. Не включать дополнительную неограниченную генерацию; ограничения нового Hub и admission проверяются до G1.
- RAGA backend опубликован на всех интерфейсах хоста. Внешняя доступность/firewall этим чтением не доказана; проверка и ограничение доступа нужны перед рабочими вызовами.
- RAGA CI не стартовал: GitHub annotation сообщает об оплате/лимите. Это BLOCKED execution, не доказанный дефект backend/frontend. Полный suite не объявляется прошедшим.
- Отдельная реплика вне VPS и restore не подтверждены. До G5 обязателен AIH-060 и решение D05.
- Репозитории и четыре entrypoint сверены; полная reproducible image attestation и браузерный вход пользователя здесь не проверялись.

G0 не меняет бизнес-сервисы, настройки доставки, ключи и доступы пользователей.
