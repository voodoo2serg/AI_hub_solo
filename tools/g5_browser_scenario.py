"""Human-facing Help/Writer/agent portability through real native auth and BFF."""
import json
from pathlib import Path
from playwright.sync_api import expect


def exercise_g5(page,base,width,artifacts):
    page.goto(base+'/admin')
    page.get_by_role('button',name='Справка',exact=True).click()
    page.get_by_label('Что нужно сделать?',exact=True).fill('перефразировать текст')
    page.get_by_role('button',name='Найти',exact=True).click()
    page.get_by_role('button',name='Открыть раздел',exact=True).click()
    expect(page.get_by_role('heading',name='Работа с текстом',exact=True)).to_be_visible()
    page.get_by_label('Учебный текст или задача',exact=True).fill('Приветствие для учебного курса')
    page.get_by_label('Это учебный текст без персональных данных',exact=True).check()
    page.get_by_role('button',name='Подготовить вариант',exact=True).click()
    expect(page.get_by_text('Вариант готов.',exact=True)).to_be_visible(timeout=25000)
    expect(page.get_by_label('Вариант',exact=True)).not_to_be_empty()
    page.get_by_role('button',name='Помощники',exact=True).click()
    with page.expect_download() as downloaded:
        page.get_by_role('button',name='Экспортировать',exact=True).first.click()
    bundle=json.loads(Path(downloaded.value.path()).read_text())
    assert set(bundle)=={'schema','profile','spec','spec_hash'}
    assert bundle['profile']=='local-synthetic'
    page.get_by_label('Импорт помощника',exact=True).set_input_files({
        'name':'agent.json','mimeType':'application/json','buffer':json.dumps(bundle).encode()})
    page.get_by_role('button',name='Импортировать как черновик',exact=True).click()
    expect(page.get_by_text('Черновик',exact=True).first).to_be_visible()
    with page.expect_response(lambda r:r.url==base+'/request' and r.request.method=='POST'
            and (r.request.post_data_json.get('payload') or {}).get('op')=='agents.restore') as restored:
        page.get_by_role('button',name='Восстановить как черновик',exact=True).first.click()
    assert restored.value.status==200
    assert restored.value.json()['test_required'] is True
    assert restored.value.json()['published'] is False
    artifacts=Path(artifacts);artifacts.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(artifacts/f'g5-controls-{width}.png'),full_page=True)
    assert page.evaluate('()=>document.documentElement.scrollWidth<=innerWidth')


def exercise_signal_writer(page,width,artifacts):
    page.goto('http://127.0.0.1:8091/')
    page.locator('#btn-new-doc').click()
    page.locator('button[data-type="paragraph"]').click()
    field=page.locator('#blocks .block-editor textarea').first
    field.fill('Учебное приветствие')
    page.locator('#blocks button[data-hub-writer]').first.click()
    dialog=page.get_by_role('dialog',name='Работа с текстом',exact=True)
    expect(dialog).to_be_visible()
    dialog.get_by_label('Это учебный текст без персональных данных',exact=True).check()
    dialog.get_by_role('button',name='Подготовить вариант',exact=True).click()
    expect(dialog.get_by_text('Вариант готов. Изменения ещё не внесены.',exact=True)).to_be_visible(timeout=25000)
    preview=dialog.get_by_label('Вариант',exact=True).input_value()
    expect(page.locator('#blocks .block-editor textarea').first).to_have_value('Учебное приветствие')
    with page.expect_response(lambda r:'/documents/' in r.url and r.url.endswith('/draft') and r.request.method=='PUT') as saved:
        dialog.get_by_role('button',name='Заменить текст',exact=True).click()
    assert saved.value.status==200
    expect(page.locator('#blocks .block-editor textarea').first).to_have_value(preview)
    dialog.get_by_role('button',name='Отменить замену',exact=True).click()
    expect(page.locator('#blocks .block-editor textarea').first).to_have_value('Учебное приветствие')
    page.screenshot(path=str(Path(artifacts)/f'g5-editor-{width}.png'),full_page=True)
    dialog.get_by_role('button',name='Закрыть',exact=True).click()
    expect(dialog).to_have_count(0)
