# Контракты G0

[Матрица](operations.json): 184 наблюдаемых операций. Для каждой раздельно записаны pin исходника, живой OpenAPI, positive/negative fixture HTTP и отсутствие live-authorized подтверждения. `observed:*` — идентификатор инвентаризации, не опубликованный operation_id Hub и не разрешение на выполнение.

## Реальные механизмы

CRM staff bearer/session и проектные ACL; CRM M2M communications — scoped HMAC principal. Signal — workspace/brand ACL; provisioning — отдельная подпись с exact issuer/subject/workspace и запретом повышения привилегий. LMS — OIDC + локальные права/подтверждённое основание доступа. RAGA — собственные bearer/API-key scopes; одного OpenAPI недостаточно для доказательства ACL.

Существующий wire v1 CRM (`app/integrations.py`) dual-read/dual-emit: `type/kind`, `event_id/idempotency_key`, подпись timestamp + raw body, correlation_id. Секреты определяет сервис-владелец; эти широкие действующие секреты не выдаются Hub.

События исходников: `deal.paid`, `access.granted/revoked`, `enrollment.desired/revoked`, `payment.received`, `course.access_granted`. Для оплаты payload содержит order/payment/project/profile IDs, currency/paid_minor/total_minor/fully_paid и correlation. Для LMS course/product binding отделён от CRM project ID. Значения из рабочего трафика не читались; ключи — подтверждение исходником, не production event capture.

## Что исполнено

95 успешных существующих тестов: CRM catalog/согласия/M2M/ПРИЗМА, Signal provisioning/compile/communication engine, LMS synthetic learning/access security. Внутренние API реально исполнялись в TestClient на SQLite/FakeRedis с fixture-авторизацией; внешние провайдеры подменены. Один CRM-тест отмечен skipped; причины в private JUnit, он не считается PASS.

Матрица не обещает единый idempotency для всех методов. Before/after readback, retries, expected-version compensation, лимиты и узкие service credentials фиксируются в AIH-031…038. Текущие `/v1` из ТЗ не существуют в Hub до реализации.

Live тесты: только OpenAPI 200 и unauthenticated 401; реальных подписанных записей/писем/платежей не делали. Положительные RAGA ACL/write/search и фактическую доставку отдельно принимает AIH-069. Отсутствие подключения = BLOCKED, не mock PASS.

Точные поля четырёх событий извлечены из AST закреплённых producer/input definitions: [исходные схемы](../../testbed/event-contracts.json). Указаны SHA, файл, строка и ссылка. Динамические поля и spreads обозначены отдельно; это SOURCE_SCHEMA, а не чтение реального трафика. Единственный пропуск существующего suite — PostgreSQL row locks; SQLite не доказывает эту гонку.
