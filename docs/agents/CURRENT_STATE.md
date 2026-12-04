# Подтверждения и границы текущей системы
Сверено4 декабря2026. Runtime proof: /opt/releases/ai-hub-openrouter-20261204/verification.json и completed.json. Резервные копии трёх БД созданы, архивы читаются; эти проверки не означают полный restore всех native БД. Новый Hub отвечает, gateway health200/закрытый catalog503 при false — ожидаемое отключение.

| Репозиторий | Проверенный main / выложенный API |
|---|---|
| Hub | 46ef3c41d3c15cdf94ebcf89935629289f2962f7 |
| SIGNAL | aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711 |
| CRM | b4edcc9d09e028201fdb80eca0d18503da4ea518 |

53 контейнера работают, прежние сохранены. Публичные health/страницы CRM/SIGNAL/site/LMS дали200. Llama3B завершила реальный запрос через API/worker,28.77s. Это synthetic actor, не браузерный вход пользователя и не реальная рассылка.
OpenRouter установлен как отключённая возможность; ключ не выводится, API403 ранее подтверждён даже без ключа. Включение обходом модели или сменой правил агентов не допускается.

## Существующие функции
Полные привязки и классы эффектов — capabilities.json. Проверены текст native routers и их монтирование: SIGNAL /api/v1; CRM /api/crm. Наличие маршрута не подтверждает, что Hub уже имеет разрешённый adapter для него.

- **crm.project.list** — READ; GET /api/crm/home/projects. native exists; new scoped adapter required. [Источник](https://github.com/voodoo2serg/voronka/blob/b4edcc9d09e028201fdb80eca0d18503da4ea518/app/crm_routers/projects_board.py).
- **crm.audience.summary** — READ; GET /api/crm/m2m/projects/{pid}/segments/export. client call verified; adapter must enforce only_sendable=true. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/services/voronka/client.py).
- **crm.import.preview** — PREPARE; POST /api/crm/projects/{pid}/audience-imports/dry-run. human upload; no model-supplied CSV URL. [Источник](https://github.com/voodoo2serg/voronka/blob/b4edcc9d09e028201fdb80eca0d18503da4ea518/app/crm_routers/audience_import.py).
- **crm.import.commit** — HUMAN_ONLY; POST /api/crm/audience-imports/{bid}/commit. guide/resume only. [Источник](https://github.com/voodoo2serg/voronka/blob/b4edcc9d09e028201fdb80eca0d18503da4ea518/app/crm_routers/audience_import.py).
- **signal.documents.list** — READ; GET /api/v1/documents. native exists; metadata-only adapter required. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/documents.py).
- **signal.content.approve** — HUMAN_ONLY; POST /api/v1/documents/{id}/approve. no agent auto-approval. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/documents.py).
- **signal.series.create** — PREPARE; POST /api/v1/message-sets. new idempotent M2M wrapper and receipt required. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/message_sets.py).
- **signal.series.steps** — PREPARE; PUT /api/v1/message-sets/{id}/steps. must add immutable revision binding/validation. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/message_sets.py).
- **signal.series.plan** — PREPARE_HELD; POST /api/v1/message-sets/{id}/plan-segment. requires idempotency/replan tests. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/message_sets.py).
- **signal.series.test** — TEST_SEND; POST /api/v1/message-sets/{id}/runs. explicit recipient-bound approval; synthetic G3 guards preserved. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/message_sets.py).
- **signal.series.launch** — LAUNCH; POST /api/v1/message-sets/{id}/release-production. blocked until native launch ACL + signed approval adapter. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/message_sets.py).
- **signal.segment.plan** — PREPARE_HELD; POST /api/v1/segment-campaigns/{id}/plan. do not combine with MessageSet backend for one plan. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/segment_campaigns.py).
- **signal.segment.launch** — LAUNCH; POST /api/v1/segment-campaigns/{id}/release-production. same launch ACL/approval prerequisite. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/segment_campaigns.py).
- **signal.segment.cancel** — STOP; POST /api/v1/segment-campaigns/{id}/cancel. verify processing/SMTP-unknown semantics. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/segment_campaigns.py).
- **signal.series.stop** — STOP; PLANNED: native batch pause/cancel and readback. implementation required before series production. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/message_sets.py).
- **signal.delivery.read** — READ; GET /api/v1/email/queue/{job_id}. SMTP accepted is not delivery proof. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/email_queue.py).
- **crm.chain.test** — TEST_SEND; POST /api/crm/action-chains/{id}/dry-run. never register as SIMULATE. [Источник](https://github.com/voodoo2serg/voronka/blob/b4edcc9d09e028201fdb80eca0d18503da4ea518/app/crm_routers/action_chains.py).
- **crm.campaign.preflight** — PREPARE; POST /api/crm/campaigns/{id}/preflight. not pure read; separate legacy backend. [Источник](https://github.com/voodoo2serg/voronka/blob/b4edcc9d09e028201fdb80eca0d18503da4ea518/app/crm_routers/campaigns.py).
- **signal.legacy.email-intent** — FORBIDDEN_FOR_EMAIL; POST /api/v1/campaign-intents/{id}/launch. preflight explicitly blocks email. [Источник](https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/apps/api/app/routers/campaigns.py).
- **hub.g3.native-builder** — PREPARE_SYNTHETIC; POST /internal/ai-hub/builder. not configured on VPS; Signal3020 missing from allowlist. [Источник](https://github.com/voodoo2serg/AI_hub_solo/blob/46ef3c41d3c15cdf94ebcf89935629289f2962f7/hub/native_builder.py).

## Навигация
CRM Workspace применяет ?project=&section=, constants.ts содержит contacts/imports/connections/campaigns. SIGNAL применяет ?view= и ?project=; project выбирает brand, ?doc= открывает документ. Источники:
- https://github.com/voodoo2serg/voronka/blob/b4edcc9d09e028201fdb80eca0d18503da4ea518/web/app/crm/Workspace.tsx
- https://github.com/voodoo2serg/voronka/blob/b4edcc9d09e028201fdb80eca0d18503da4ea518/web/app/crm/constants.ts
- https://github.com/voodoo2serg/signal/blob/aa4ab80dbb61102b35fa4dafe8a9ca4f06f64711/web/app.js
Существующие параметры — основание для реестра навигации. Новые guided-return/resume и полнота переходов с правами на мобильном пока требуют реализации/браузерной приёмки.

## Блокеры перед реальными эффектами
Launch-права native, точные порты/привязки, CAS по версиям контента, управление series batch stop, независимая проверка согласий перед SMTP, idempotent native receipts и восстановление UNKNOWN. G3 contract остаётся неактивным/synthetic. Открытые операторские issues: CRM107/108, SIGNAL82. G5#79 не слит.
