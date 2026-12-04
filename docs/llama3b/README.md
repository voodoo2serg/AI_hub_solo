# Llama 3.2 3B — локальный профиль
Выбран владельцем 04.12.2026 вместо Gemma E4B из-за ограниченного запаса памяти VPS.
HUB_MODEL=llama3.2:3b
HUB_MODEL_DIGEST=sha256:a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72
Модель уже установлена, Q4_K_M, 2 019 393 189 байт. Профиль: 1024 context / 48 output / 1 CPU thread / 0 GPU / keep_alive=0. Платные и внешние модели не включаются.
Для отдельного контейнера Ollama использовать 3 GiB RAM, memory-swap=3 GiB, CPU=1, один parallel request и одну loaded model. Не повышать нагрузку общей RAGA Ollama и не открывать порт наружу. Read-only models directory. Существующий compose Ollama limit 2304m сам по себе не подтверждает вместимость 3B: нужен deployment override с 3g.

## Реальная проверка
На VPS отдельный удаляемый контейнер, точный Ollama image sha256:dacbdaa86a43fb9ed58174a53d15627780829ba4c34badb15263d4104c0a37ec, лимит 3 GiB/1 CPU, без опубликованных портов и production secrets.
Синтетический вопрос «Ответь коротко по-русски: что такое учебный курс?» получил осмысленный ответ: done=true, 31 output token, 20.57 s, load 7.73 s, OOMKilled=false. Это одна проверка вместимости, не SLA/нагрузочный тест и не доказательство Hub end-to-end.
До запуска доступно 5 814 583 296 байт RAM, сразу после ответа 3 888 058 368; Linux может сохранять файловый кэш. Временный контейнер удалён, swap не добавлен.
10 профильных тестов (6 Gemma + 4 Llama3B) прошли локально: конфигурация/контракты, bootstrap/job, capacity/unload, digest mismatch. Существующие Llama1B defaults сохранены.
Hub end-to-end и deployment проверяются отдельно после ручного merge. G5 #79 не входит в этот PR.
