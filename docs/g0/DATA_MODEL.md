# DATA_MODEL — контракт G0

Новые таблицы пока не созданы. Этот документ — вход AIH-008; fixtures не являются production mapping.

`hub_workspace` связан отдельными версионированными Binding с `crm_project_id`, `signal_workspace_id/brand_id`, `lms_course_id`, `raga_project_id/world_id`. Тип ID и владелец обязательны; строковое совпадение ID не означает доступ. Проверочный набор содержит два workspace, по два CRM project, Signal brand и LMS course: [JSON](../../testbed/workspaces.json).

Идентичность: issuer/sub; email — изменяемый контакт, не ключ объединения. Actor grants и права конечного сервиса пересекаются; привязка или роль может быть отозвана между планированием и эффектом. Новое создание/сопоставление контактов не объединяет автоматически старый CMS профиль и покупателя.

Hub entities: Conversation/Message (оригинал), AgentVersion, Task/Job/Step/Outbox, ContextManifest, ModelCall, BudgetReservation/Settlement, MemoryCandidate/ApprovedMemory/Projection, KnowledgeSourceVersion, Approval, AuditEvent, Artifact, DeletionRequest/Tombstone, BackupManifest. Для каждой сущности: workspace, actor/source, версия, timestamps и references; для изменяющего действия — idempotency и expected version.

PostgreSQL — canonical state. RAGA — отзываемая поисковая проекция с source/version/ACL; Redis — восстановимая очередь/кэш. Идентификаторы платежей/курсов и текущее право выдачи перечитываются у владельцев, а не из summary или памяти.

Сроки всех новых категорий Hub: до запроса удаления, ttl_days=null. Текущие правила CRM/ПРИЗМЫ неизменны. Удаление должно отзывать производные/embedding/cache/export; при restore tombstones применяются до доступа пользователю. Копии также без автоматического срока; требуется отдельный бюджет хранения и процедура удаления. Реализация и restore drill — AIH-060.
