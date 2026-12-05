"""Human-visible acceptance of the shared control page on real native hosts."""
import os
from pathlib import Path
from playwright.sync_api import expect

def saved_policy(page,base):
    return page.evaluate("""async base=>{
      const meta=await (await fetch(base+'/meta',{credentials:'same-origin'})).json();
      const response=await fetch(base+'/request',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-Hub-CSRF':meta.csrf},body:JSON.stringify({action:'workspace',scope_id:meta.scopes[0].id,payload:{op:'status',data:{}}})});
      if(!response.ok)throw Error('Policy read failed');return await response.json();
    }""",base)

def exercise_control(page,base,width,artifacts):
    page.goto(base+"/admin")
    expect(page.get_by_role("heading",name="Помощник · Соло-PR",exact=True)).to_be_visible()
    note="Учебная заметка "+str(width)
    page.get_by_label("Что запомнить",exact=True).fill(note)
    page.get_by_label("Это учебный пример без персональных данных",exact=True).check()
    page.get_by_role("button",name="Предложить заметку",exact=True).click()
    row=page.locator("article").filter(has=page.get_by_role("heading",name=note,exact=True))
    row.get_by_role("button",name="Проверить",exact=True).click()
    row.get_by_role("button",name="Утвердить",exact=True).click()
    expect(row.get_by_text("Утверждено",exact=True)).to_be_visible()
    row.get_by_role("button",name="Не использовать",exact=True).click()
    expect(row.get_by_text("Не используется",exact=True)).to_be_visible()
    page.get_by_role("button",name="Настройки",exact=True).click()
    if os.getenv("G1_FIXTURE_CATALOG")=="1":
        model=page.get_by_label("Модель",exact=True)
        initial=model.input_value()
        other="llama3.2:3b" if initial=="llama3.2:1b" else "llama3.2:1b"
        model.select_option(other)
        page.get_by_role("button",name="Сохранить",exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("Настройки сохранены")
        expect(page.get_by_label("Модель",exact=True)).to_have_value(other)
        page.reload()
        page.get_by_role("button",name="Настройки",exact=True).click()
        expect(page.get_by_label("Модель",exact=True)).to_have_value(other)
        page.get_by_label("Модель",exact=True).select_option(initial)
        page.get_by_role("button",name="Сохранить",exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("Настройки сохранены")
    page.get_by_label("Режим",exact=True).select_option("local-only")
    page.get_by_role("button",name="Сохранить",exact=True).click()
    expect(page.get_by_role("status")).to_contain_text("Настройки сохранены")
    # Verify the actual saved policy rather than requiring an explanatory
    # sentence to remain permanently visible in the operator interface.
    policy=saved_policy(page,base)
    assert policy['paid_enabled'] is False
    assert policy['external_enabled'] is False
    if os.getenv("G1_FIXTURE_OPENROUTER")=="1":
        from urllib.parse import urlsplit
        model=page.get_by_label("Модель",exact=True)
        initial=model.input_value()
        model.select_option("google/gemma-4-31b-it:free")
        page.get_by_role("button",name="Сохранить",exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("Настройки сохранены")
        policy=saved_policy(page,base)
        assert policy['external_enabled'] is True and policy['paid_enabled'] is False
        assert policy['model']=='google/gemma-4-31b-it:free'
        origin=urlsplit(base)
        home=origin.scheme+"://"+origin.netloc+("/crm/" if "/api/crm/" in base else "/")
        page.goto(home)
        page.locator("solo-copilot #launch").wait_for(state="visible")
        page.locator("solo-copilot #launch").click()
        expect(page.locator("solo-copilot #profile")).to_contain_text("OpenRouter")
        page.locator("solo-copilot #new").click()
        page.locator("solo-copilot #text").fill("Придумай краткое учебное приветствие")
        page.locator("solo-copilot #send").click()
        expect(page.locator("solo-copilot #status")).to_contain_text("Подтвердите")
        page.locator("solo-copilot #confirmed").check()
        page.locator("solo-copilot #send").click()
        expect(page.locator("solo-copilot .assistant").last).to_contain_text("Добро пожаловать",timeout=12000)
        page.goto(base+"/admin")
        page.get_by_role("button",name="Настройки",exact=True).click()
        page.get_by_label("Модель",exact=True).select_option(initial)
        page.get_by_role("button",name="Сохранить",exact=True).click()
        expect(page.get_by_role("status")).to_contain_text("Настройки сохранены")
    page.get_by_role("button",name="Помощники",exact=True).click()
    name="Учебный автор "+str(width)
    page.get_by_label("Название",exact=True).fill(name)
    page.get_by_label("Как должен отвечать помощник",exact=True).fill("Отвечай кратко по-русски.")
    page.get_by_role("button",name="Сохранить черновик",exact=True).click()
    draft=page.locator("article").filter(has_text="Черновик").filter(has=page.get_by_role("heading",name=name,exact=True))
    draft.get_by_role("button",name="Проверить",exact=True).click()
    expect(page.get_by_role("status")).to_contain_text("Проверка пройдена",timeout=15000)
    draft.get_by_role("button",name="Опубликовать",exact=True).click()
    expect(page.locator("article").filter(has_text="Опубликован").filter(has=page.get_by_role("heading",name=name,exact=True))).to_be_visible()
    page.get_by_role("button",name="Задания",exact=True).click()
    title="Учебное задание "+str(width)
    page.get_by_label("Учебное задание",exact=True).fill(title)
    page.get_by_role("button",name="Подготовить задание",exact=True).click()
    task=page.locator("article").filter(has=page.get_by_role("heading",name=title,exact=True))
    for _ in range(4):task.get_by_role("button",name="Продолжить",exact=True).click()
    expect(task.get_by_text("Готово",exact=True)).to_be_visible(timeout=20000)
    page.get_by_role("button",name="Разбор ответа",exact=True).click()
    page.get_by_role("button",name="Открыть разбор",exact=True).click()
    expect(page.locator("pre")).to_contain_text('"layers"')
    expect(page.locator("pre")).not_to_contain_text('"messages"')
    page.get_by_label("Показать отправленный контекст",exact=True).check()
    page.get_by_role("button",name="Открыть разбор",exact=True).click()
    expect(page.locator("pre")).to_contain_text('"messages"')
    page.get_by_role("button",name="Заметки",exact=True).click()
    artifacts=Path(artifacts);artifacts.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(artifacts/f"control-{width}.png"),full_page=True)
    assert page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth")

