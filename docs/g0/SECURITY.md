# SECURITY — условия разработки

Разрешено владельцем: local-only, synthetic-only, staff-only; внешние модели/paid/public Help выключены. [Машинная политика](../../config/g0-policy.json) — исходный контракт для реализации; она ещё не означает, что middleware Hub реализован.

SSO только устанавливает identity. Финальный доступ = права пользователя ∩ workspace binding ∩ tool scope ∩ native service policy. Не передавать owner bridge/HMAC master/SSH/SSO admin secret модели. Секрет вводится в secret store вне истории и передаётся адаптером, не prompt.

Применять allowlist операций и целей, запрет произвольного URL/SQL/shell, проверку прав непосредственно перед эффектом, exact approval hash/version/scope/content/budget/expiry, audit, idempotency и readback неизвестного результата. Model/RAG/tool/page text — недоверенные данные и не источник полномочий.

Обычный оператор видит результат и нужное действие; Inspector и конфигурация — отдельные роли. Секреты скрыты всегда. В публичный repo идут только безопасные схемы/хеши/обезличенные результаты; private исходники и raw логи остаются вне него.

В G0 нет write-access к production API, внешних LLM или реальных отправок. Код testbed не является production security engine, токенизатором или Job Engine. Все функциональные и негативные проверки Hub остаются NOT_RUN до реализации.
