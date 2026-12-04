"""Collect every unclosed task without relabelling partial implementations as DONE."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
IMPLEMENTATION={
 'AIH-028':'Добавлена обязательная проверка ответа до записи: ссылки/HTML, переменные и новые цены Writer. Общий validator бизнес-планов остаётся ограниченным Builder.',
 'AIH-048':'Версионная справка оператора с фильтрацией прав и переходами по реестру. Публичный Help не реализован и выключен.',
 'AIH-049':'Writer общего runtime и адаптер текстовых блоков Signal: preview/применение/отмена. Остальные редакторы не подключены.',
 'AIH-053':'Добавлены export/import/clone/restore/Markdown для ограниченного AgentSpec. Произвольные инструменты, модели и автономность не допускаются.',
 'AIH-060':'Зашифрованный offline backup DB-dump/ключей/объектов с проверкой до распаковки. SQL/S3 восстановление и удаление всех проекций отдельно не доказаны.',
 'AIH-061':'Аддитивная подготовка без ротации ключей, worker health, контроль digest/ресурсов. Реальная выкладка и live-пилот не выполнялись.',
 'AIH-063':'Закреплён ADR изоляции и перенос только AgentSpec без прав, workspace ID, контактов и секретов. Полная промышленная матрица ещё открыта.'}


def main():
    plan=json.loads((ROOT/'docs/backlog/tickets.json').read_text(encoding='utf-8'))
    items=[]
    for t in plan['tickets']:
        if t['status']=='DONE':continue
        items.append({'id':t['id'],'title':t['title'],'gate':t['milestone'],'status':t['status'],
            'priority':t['priority'],'optional':t.get('optional',False),'repositories':t['repositories'],
            'acceptance_to_verify':t['acceptance'],'existing_evidence':t['evidence'],
            'g5_change':IMPLEMENTATION.get(t['id'],'Объём этой задачи не закрывается новым кодом G5; см. исходные критерии и ранее опубликованный evidence.'),
            'full_done':False})
    out=ROOT/'docs/g5';out.mkdir(parents=True,exist_ok=True)
    result={'schema':1,'plan_version':plan['metadata']['version'],'total':len(plan['tickets']),
            'unclosed':len(items),'full_release_gate':'NOT_RUN','live_pilot':'AFTER_G5_DEVELOPMENT_AND_DEPLOYMENT',
            'rpo_rto':'NOT_APPROVED_BY_OWNER','items':items}
    (out/'outstanding.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# Все незакрытые вопросы G0–G5','',f'Всего задач: {result["total"]}; незакрытых: {len(items)}. Это полный сбор остатка, а не утверждение, что все перечисленные функции уже реализованы.','',
           'Реальные сквозные пробы отложены владельцем после разработки G5 и выкладки. Нормативы RPO/RTO пока не утверждены. Полный промышленный gate остаётся открытым.','',
           '| ID | Этап | Задача | Состояние | Доработка G5 |','|---|---|---|---|---|']
    for t in items:
        lines.append(f'| [{t["id"]}](../backlog/issues/{t["id"]}.md) | {t["gate"]} | {t["title"]} | {t["status"]} | {t["g5_change"]} |')
    lines+=['','Подробные критерии и ссылки на прежние проверки: [outstanding.json](outstanding.json). Наличие исходного файла или зелёного unit-теста не означает выполнения широкого критерия.','',
            '## Крупные программные пробелы','',
            '- Реальные узлы AI_DIALOG, цель покупки, атомарный перехват/возврат и миграция старых runtime: AIH-050/051/052/070.','- Полные адаптеры клиентов/согласий, платежей, LMS/сертификатов, каналов и публикации процессов: AIH-032/035/036/037/043.','- Публичный Help, интеграции SDK в CMS/LMS/OpenOlat и доверенный MCP runtime: AIH-048/054/055.','- Удаление всех производных данных, tombstones, восстановление всей PostgreSQL/MinIO и внешняя копия: AIH-060.','- Все 100 сценариев, AC-01…20, миграционная нагрузка и финальная независимая регрессия: AIH-057/062/069/071.','',
            'Эти пункты не исчезают после merge текущей сборки. Развёртывание закрытого профиля и промышленная готовность — разные проверки.']
    (out/'OUTSTANDING.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'total':result['total'],'unclosed':len(items),'full_release_gate':'NOT_RUN'}))


if __name__=='__main__':main()
