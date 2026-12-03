# G3: подготовка закрытого теста

Это инструкция будущей согласованной выкладки. Никаких изменений работающих сервисов данный набор PR не выполняет.

## Порядок

1. Ручной merge Hub №77, Signal №79, CRM №104. Зафиксировать actual merge SHA и резервные копии Hub/CRM/Signal БД и защищённых конфигураций.
2. Оставить Hub/native флаги выключенными. Выполнить scripts/prepare_g3.py: существующие файлы/ключи не заменяются; builder-bindings.json создаётся пустым, mode 0600, UID 10001 на Linux root.
3. Hub upgrade добавляет g3_0003 и INSERT-only версии/решения, не переписывает сообщения. Мигратор отдельно от runtime. Native миграции: CRM 0021, Signal 0024; исторические DDL зафиксированы и не импортируют изменяемые runtime models.
4. Создать **отдельный** учебный CRM Project со status=ai_hub_test и учебный Signal Brand с product_tag=ai_hub_test. Не помечать существующий рабочий проект учебным. Не добавлять реальных участников, подключений или Entry/Run.
5. Назначить допустимые текущие native роли и точное сопоставление проверенного Hub actor → native account. Нельзя автоматически объединять людей по email. Для общей истории через два сервиса нужны прежние проверенные OIDC links и явно разрешённые scope aliases.
6. Создать разные случайные dedicated ключи Hub→Signal и Hub→CRM. Это новые ключи, не bridge keys BFF→Hub, ACCESS_ADMIN_SECRET, SMTP или ключ супер-администратора.
7. В каждом native сервисе защищённые JSON-файлы:
   - AI_HUB_BUILDER_KEYS_FILE: workspace → dedicated key;
   - AI_HUB_BUILDER_BINDINGS_FILE: workspace → {scope: native project/brand ID, actors: {Hub actor: native account ID}, synthetic: true}.
   Права файлов — только root и фактический runtime UID. Ключи никогда не возвращаются браузеру/модели.
8. На Hub protected builder-bindings.json: workspace → synthetic=true, source_scopes=[точные service:scope], signal/voronka → scope, фиксированный внутренний url, проверенный public_url и dedicated key. По умолчанию {}. Endpoint не задаётся моделью или операторской формой.
9. Compose Hub уже монтирует builder_bindings. В native репозиториях есть **необязательный** deploy/ai-hub-builder.override.yaml с нужными service keys (signal-api/api), mounts и AI_HUB_BUILDER_ENABLED по умолчанию 0. Он не меняет текущий production compose.
10. Присоединять native API к solo-ai-hub-g1 только **с сохранением всех действующих сетей** и выделенными aliases signal-api / voronka-api. Не заменять список сетей вслепую. Допускаются внутренние порты 8000, fixture loopback 8091/8092; произвольные endpoints, redirects и metadata IP запрещены.
11. Только после проверки резервных копий, версий, roles/scopes, namespace и bind mounts включить закрытый synthetic/staff пилот отдельным решением владельца. Работающие рассылки, модели L2/L3 и публичный доступ не включаются.

## Проверка готовности

Оператор из обычного native входа открывает Конструктор, создаёт одну учебную цепочку, правит, симулирует, согласует и сохраняет. В обеих БД видны native draft/version IDs, но нет активной рассылки, Entry, Run или EmailQueueJob. Повтор сохранения возвращает прежние объекты. Смена роли, project/brand или native revision должна блокировать действие. Обычная email-функциональность вне Builder должна сохранять работоспособность.

Изолированное испытание tools/g3_live_smoke.py запускается только с явным G3_ISOLATED_ACCEPTANCE=1 в offline namespace и выделенными тестовыми БД. tools/g3_native_fixture.py не входит в production routers; содержит только guarded test hooks. Source artifacts экспортируют allowlist .py/static files, без .env, runtime БД и ключей.

## Отключение, конфликт и совместимость

Сначала глобальный flags.enabled=false и native AI_HUB_ENABLED=0; затем AI_HUB_BUILDER_ENABLED=0. Штатные пути CRM/Signal независимы от Hub.

Отмена не стирает историю. Компенсация сначала сравнивает native fingerprint/revision; конфликт переводится на ручное разрешение. In-flight сохранение может завершиться после остановки: это не отправка, результат проверяется readback. Нельзя называть уже сохранённый объект несуществующим.

Не выполнять native downgrade при наличии receipts/nonces: миграции откажут. На пустой тестовой БД downgrade возможен. При наличии учебных объектов сохранять native код с activation/queue guards даже при отключении или compatibility rollback Hub; старый native код без защиты не является безопасным rollback. Предпочитать roll forward. Перед Hub rollback завершить/отменить открытые планы; данные и ключи не удалять.

Offsite backup/restore, полноценное удаление по запросу и production rollout остаются AIH-060/061. Все данные Hub — до запроса удаления.
