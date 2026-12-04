"""Versioned first-party guidance. Navigation keys are code-owned, never model URLs."""
import re
from fastapi import HTTPException
from hub.control import digest, need
from hub.policy import clean

REVISION = 'g5-help-1'
PAGES = (
    ('memory','Заметки','memory.write','памят|замет|запом',
     'Откройте заметки, предложите текст и передайте на проверку. В ответы попадают только утверждённые версии.'),
    ('knowledge','Материалы','knowledge.manage','знан|материал|документ|загруз',
     'Загрузите учебный файл, дождитесь проверки и выберите «Использовать в ответах». Отозванная версия не используется.'),
    ('builder','Конструктор','builder.write','цепоч|ворон|сери|письм',
     'Опишите учебную серию, проверьте тексты, выполните проверку без отправки и согласуйте сохранение. Сохраняются неактивные черновики.'),
    ('writer','Работа с текстом','chat','текст|сократ|перепис|редакт',
     'Вставьте короткий учебный текст, выберите действие и получите вариант. Перенос в редактор требует вашего выбора; публикации и отправки нет.'),
    ('agents','Помощники','hub.manage','агент|помощник|инструкц',
     'Сохраните черновик помощника, проверьте его и опубликуйте новую версию. Восстановление старой версии также создаёт проверяемый черновик.'),
    ('settings','Настройки','hub.manage','настро|подключ|модел',
     'В настройках проекта доступны режим работы и подключения. Для внешних моделей и платных вызовов нужен отдельный допуск; в текущем профиле они выключены.'),
    ('pilot','Проверка системы','hub.manage','ошиб|не работа|провер|диагност',
     'Выберите цепочку и запустите проверку системы. Карточка содержит результат наблюдения и следующий шаг. Проверка соединения не подтверждает доставку.'),
    ('history','Переписка','history.export','истор|переписк|экспорт',
     'Откройте переписку для поиска и выгрузки своих сообщений. Чужая переписка не включается в результаты.'),
)


def ask(p, data):
    need(p,'chat')
    if set(data)-{'query'} or not isinstance(data.get('query',''),str) or len(data.get('query',''))>200:
        raise HTTPException(422,'invalid_help_query')
    query = data.get('query','').strip()
    if query:clean(query)
    pages = [x for x in PAGES if x[2] in p.caps and (x[0]!='pilot' or 'inspect' in p.caps)]
    matches = [x for x in pages if not query or re.search(x[3],query,re.IGNORECASE)]
    return {'version':REVISION,'source_hash':digest(PAGES),'found':bool(matches),
            'items':[{'key':x[0],'title':x[1],'text':x[4],'source':REVISION+':'+x[0],
                      'navigation':{'host':p.host,'page':x[0]}} for x in matches],
            'unknown':None if matches else 'В проверенной справке ответа нет. Передайте вопрос администратору.'}
