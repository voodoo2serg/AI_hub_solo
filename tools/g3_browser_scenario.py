"""Human-visible Builder acceptance. Real host UI/BFF; synthetic model, no native writes here."""
from pathlib import Path
from playwright.sync_api import expect
def exercise_builder(page,base,width,artifacts):
    page.goto(base+"/admin")
    page.get_by_role("button",name="Конструктор",exact=True).click()
    page.get_by_label("Что нужно подготовить",exact=True).fill("Учебная цепочка о коммуникациях")
    page.get_by_label("Количество писем",exact=True).select_option("2")
    page.get_by_label("Интервал между письмами (минут)",exact=True).fill("60")
    page.get_by_label("Это учебный пример без персональных данных",exact=True).check()
    page.get_by_role("button",name="Подготовить черновик",exact=True).click()
    expect(page.get_by_text("Черновик готов",exact=True)).to_be_visible(timeout=25000)
    expect(page.get_by_label("Текст письма 1",exact=True)).not_to_be_empty()
    page.get_by_label("Текст письма 2",exact=True).fill("Учебное напоминание после первого письма.")
    page.get_by_role("button",name="Сохранить правки",exact=True).click()
    page.get_by_role("button",name="Проверить без отправки",exact=True).click()
    expect(page.get_by_text("Проверено без отправки",exact=True)).to_be_visible()
    expect(page.get_by_text("Отписка: Цепочка остановлена",exact=True)).to_be_visible()
    expect(page.get_by_text("Повторная регистрация: Дубль не создан",exact=True)).to_be_visible()
    artifacts=Path(artifacts);artifacts.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(artifacts/f"builder-{width}.png"),full_page=True)
    assert page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth")
    page.get_by_role("button",name="Остановить",exact=True).click()
    expect(page.get_by_text("Остановлено",exact=True)).to_be_visible()
