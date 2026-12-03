"""Native login/UI/BFF exercised; live transports deliberately remain deferred."""
import json
from pathlib import Path
from playwright.sync_api import expect


def exercise_pilot(page, base, width, artifacts):
    page.goto(base + "/admin")
    page.get_by_role("button", name="Проверка системы", exact=True).click()
    expect(page.get_by_role("heading", name="Проверка системы", exact=True)).to_be_visible()
    with page.expect_response(lambda r: r.url == base + "/request"
            and r.request.method == "POST"
            and r.request.post_data_json.get("action") == "workspace"
            and (r.request.post_data_json.get("payload") or {}).get("op") == "pilot.run") as ran:
        page.get_by_role("button", name="Проверить систему", exact=True).click()
    assert ran.value.status == 200, ran.value.text()
    expect(page.get_by_text("Проверка завершена.", exact=True)).to_be_visible(timeout=50000)
    expect(page.get_by_role("heading", name="Есть незавершённые проверки", exact=True)).to_be_visible()
    expect(page.get_by_text("После G5 и выкладки", exact=True)).to_have_count(7)
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Скачать отчёт", exact=True).click()
    report = json.loads(Path(downloaded.value.path()).read_text())
    assert report["report"]["release_authorized"] is False
    assert report["report"]["release_gate"] == "NOT_RUN"
    assert report["report"]["limits"]["business_sends"] == 0
    assert len([c for c in report["report"]["checks"] if c["status"] == "DEFERRED"]) == 7
    rid = report["id"]
    artifacts = Path(artifacts)
    artifacts.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(artifacts / f"preflight-{width}.png"), full_page=True)
    assert page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth")
    page.reload()
    page.get_by_role("button", name="Проверка системы", exact=True).click()
    # Read the saved snapshot through the actual native BFF without a fresh probe.
    result = page.evaluate("""async ({base,id}) => {
      const m = await (await fetch(base+'/meta',{credentials:'same-origin'})).json();
      const response = await fetch(base+'/request',{method:'POST',credentials:'same-origin',
        headers:{'content-type':'application/json','x-hub-csrf':m.csrf},
        body:JSON.stringify({action:'workspace',scope_id:m.scopes[0].id,
          payload:{op:'pilot.get',id,data:{}}})});
      if(!response.ok)throw Error('snapshot unavailable');
      return await response.json();
    }""", {"base":base,"id":rid})
    assert result == report
