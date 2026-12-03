"""Render development navigation from the canonical backlog (stdlib only)."""
import html, json, pathlib
from plan_graph import gate_edges

ROOT=pathlib.Path(__file__).resolve().parents[1]
def render():
 d=json.loads((ROOT/'docs/backlog/tickets.json').read_text(encoding='utf-8'))
 ts=d['tickets'];by={t['id']:t for t in ts}
 def out(path,text):
  p=ROOT/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text.rstrip()+'\n',encoding='utf-8')
 def links(xs,prefix='issues/'):
  return ', '.join(f'[{x}]({prefix}{x}.md)' for x in xs) or '—'
 statuses={status:sum(t['status']==status for t in ts) for status in sorted({t['status'] for t in ts})}
 intro='# Backlog v1.1\n\n72 уникальных AIH-ID. Статусы задач: '+', '.join(f'{k}: {v}' for k,v in statuses.items())+'. Функциональные AC остаются NOT_RUN до реализации. Приоритеты не запрещают параллельную работу; включение определяется зависимостями и gate.\n\n[План выпуска](../RELEASE_PLAN.md) · [Результат G0](../g0/README.md) · [Интерактивный индекс](index.html) · [JSON](tickets.json) · [Матрица AC](../ACCEPTANCE.md)\n\n'
 for g in d['release_gates']:
  own=[t for t in ts if t['milestone']==g['id']]
  intro+=f"## {g['id']} — {g['title']}\n\n{g['restriction']}\n\nСтатус gate: {g['status']}.\n\n| Тикет | Задача | Приоритет | Статус | Зависимости |\n|---|---|---|---|---|\n"
  for t in own:intro+=f"| [{t['id']}](issues/{t['id']}.md) | {t['title']} | {t['priority']}{' / опция' if t.get('optional') else ''} | {t['status']} | {links(t['depends_on'])} |\n"
  intro+='\n'
 out('docs/backlog/README.md',intro)
 ac='# Приёмка AC-01…AC-20\n\nЭто запланированное покрытие, не пройденные тесты. Полный gate — AIH-062/G5. Часть AC может проверяться в пилоте, окончательный PASS относится только к финальному manifest.\n\n| AC | Результат | Задачи | Evidence |\n|---|---|---|---|\n'
 for req,result in d['acceptance_results'].items():ac+=f"| {req} | {result['status']} | {links(result['tickets'],'backlog/issues/')} | {'; '.join(result['evidence']) or 'Нет'} |\n"
 ac+='\n## Покрытие остальных требований\n\n'
 for family in ['functional_requirements','modules','documents']:
  ac+=f'### {family}\n\n| Требование / документ | Задачи |\n|---|---|\n'
  for req,xs in d['coverage'][family].items():ac+=f'| {req} | {links(xs,"backlog/issues/")} |\n'
  ac+='\n'
 out('docs/ACCEPTANCE.md',ac)
 dep='# Граф зависимостей v1.1\n\nСгенерировано из tickets.json. Стрелка: обязательная зависимость → задача. Волны не равны неделям; длина пути не определяет календарный срок.\n\n'
 dep+='```mermaid\nflowchart LR\n'
 for gate in d['release_gates']:dep+=f'  {gate["id"]}["{gate["title"]}"]\n'
 for a,b in gate_edges(d['release_gates']):dep+=f'  {a} --> {b}\n'
 dep+='```\n\nРёбра — только подтверждённые зависимости контрольных задач, с удалением транзитивных связей. G2 и G3 могут развиваться параллельно после своих общих зависимостей.\n\n## Вычисленные волны\n\n'
 for n,w in enumerate(d['dependency_waves'],1):dep+=f'{n}. {links(w,"backlog/issues/")}\n'
 dep+='\n## Полный граф\n\n```mermaid\nflowchart TD\n'
 for t in ts:dep+=f'  {t["id"].replace("-", "")}\n'
 for t in ts:
  for p in t['depends_on']:dep+=f'  {p.replace("-", "")} --> {t["id"].replace("-", "")}\n'
 dep+='```\n'
 out('docs/DEPENDENCIES.md',dep)
 esc=lambda s:html.escape(str(s))
 parts=['<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Соло-PR AI Hub — план v1.1</title><style>body{margin:0;background:#fdf5e6;color:#293d49;font:16px/1.6 system-ui}main{max-width:1120px;margin:auto;padding:28px 20px 70px}h1{font-size:clamp(28px,5vw,44px);line-height:1.15}h2{color:#a65343}a{color:#8e4235}section,details{background:#fff;border:1px solid #ded5c5;border-radius:12px;padding:20px;margin:16px 0}summary{cursor:pointer;font-weight:650}label{display:grid;gap:4px}input,select,button{font:inherit;padding:9px;min-height:44px;border:1px solid #bbb;border-radius:6px}button{background:#a65343;color:white;cursor:pointer}.filters{display:flex;flex-wrap:wrap;gap:12px;position:sticky;top:0;background:#fdf5e6;padding:12px 0}.meta{font-size:13px;color:#4b5d6c}.tag{display:inline-block;background:#edf1e9;padding:2px 8px;border-radius:15px;margin:3px;font-size:12px}code{overflow-wrap:anywhere}pre{white-space:pre-wrap}li{margin:8px 0}:focus-visible{outline:3px solid #daa520}@media(max-width:600px){main{padding:18px 12px}.filters{position:static}.filters label{width:100%}section,details{padding:14px}}</style><main><p>ОСНОВА РАЗРАБОТКИ · v1.1 · 03.12.2026</p><h1>Глобальный ИИ-ассистент Соло-PR</h1><p>72 тикета. Сохранены исходные 63 ID, добавлены 9 задач по аудиту. G0 и первый текстовый срез G1 приняты ручным merge; дополнение G1 и локальная основа G2 проходят review. Полные функциональные AC остаются NOT_RUN.</p><p><a href="../RELEASE_PLAN.md">План выпуска</a> · <a href="tickets.json">JSON</a> · <a href="../ACCEPTANCE.md">Приёмка</a> · <a href="../DEPENDENCIES.md">Граф зависимостей</a></p><h2>Поставка</h2>']
 for g in d['release_gates']:parts.append(f'<section><strong>{g["id"]} — {esc(g["title"])}</strong><p>{esc(g["restriction"])}</p><p class="meta">Зависимостей с контрольными задачами: {g["ticket_count"]}; минимальная волна: {g["earliest_wave"]}. {esc(g["status"])}.</p></section>')
 parts+=['<h2>Тикеты</h2><div class="filters"><label>Поиск<input id="q" type="search" placeholder="Название, AIH-ID, критерий"></label><label>Gate<select id="gate"><option value="">Все</option>'+''.join(f'<option>{g["id"]}</option>' for g in d['release_gates'])+'</select></label><label>Приоритет<select id="priority"><option value="">Все</option><option>P0</option><option>P1</option></select></label><button id="expand">Раскрыть найденные</button><span id="count" role="status"></span></div>']
 for t in ts:
  parts.append(f'<details class="ticket" id="{t["id"]}" data-gate="{t["milestone"]}" data-priority="{t["priority"]}"><summary>{t["id"]} — {esc(t["title"])}</summary><p><span class="tag">{t["priority"]}</span><span class="tag">{t["milestone"]}</span><span class="tag">{esc(t["status"])} / {esc(t["evidence"]["status"])}</span></p><p>{esc(t["scope"])}</p><p class="meta">{esc(t["owner"])} · {esc(", ".join(t["repositories"]))}</p><p>Зависимости: '+(' '.join(f'<a href="#{x}">{x}</a>' for x in t['depends_on']) or 'нет')+'</p><h3>Готово, когда</h3><ol>'+''.join('<li>'+esc(a)+'</li>' for a in t['acceptance'])+'</ol><p><strong>Проверка:</strong> '+esc(t['verification'])+'</p><p><a href="issues/'+t['id']+'.md">Полный тикет и пакеты реализации</a></p></details>')
 parts+=['<script>const cards=[...document.querySelectorAll(".ticket")],q=document.querySelector("#q"),g=document.querySelector("#gate"),p=document.querySelector("#priority");function filter(){let n=0;for(const c of cards){c.hidden=!!((q.value&&!c.textContent.toLowerCase().includes(q.value.toLowerCase()))||(g.value&&c.dataset.gate!==g.value)||(p.value&&c.dataset.priority!==p.value));if(!c.hidden)n++;}document.querySelector("#count").textContent=n+" / "+cards.length;}[q,g,p].forEach(x=>x.addEventListener("input",filter));document.querySelector("#expand").onclick=()=>cards.filter(c=>!c.hidden).forEach(c=>c.open=true);function locate(){const c=document.getElementById(location.hash.slice(1));if(c?.classList.contains("ticket")){q.value=g.value=p.value="";filter();c.open=true;c.scrollIntoView();}}addEventListener("hashchange",locate);filter();locate();</script></main></html>']
 out('docs/backlog/index.html',''.join(parts))
 for t in ts:out('docs/backlog/issues/'+t['id']+'.md',t['issue_body'])
 print(json.dumps({'rendered':len(ts),'waves':len(d['dependency_waves'])}))
if __name__=='__main__':render()
