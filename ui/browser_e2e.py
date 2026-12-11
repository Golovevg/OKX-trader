"""Real Chromium -> React -> HTTP -> independent offline worker -> result graph."""
import os
from decimal import Decimal
from playwright.sync_api import sync_playwright,expect

BASE=os.environ.get("OKX_BROWSER_BASE","http://127.0.0.1:8766")

def run():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        page=browser.new_page(viewport={"width":1440,"height":900})
        page.set_default_timeout(15000)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(BASE)
        expect(page.get_by_text("API доступен",exact=True)).to_be_visible()
        for name in ("Стратегии","Конструктор","Портфели","Данные","Торговля","Система","Исследования"):
            page.get_by_role("navigation",name="Разделы").get_by_role("link",name=name,exact=True).click()
            expect(page.get_by_role("heading",level=1,name=name,exact=True)).to_be_visible()
        # Exercise only mocked control responses; never call a real Paper command.
        page.get_by_role("navigation",name="Разделы").get_by_role("link",name="Торговля",exact=True).click()
        url="**/api/engine/paper/control"
        page.route(url,lambda route:route.fulfill(json={"available":True,"paused":True,"worker_alive":True}))
        page.reload()
        expect(page.get_by_role("button",name="Разрешить входы")).to_be_disabled()
        expect(page.get_by_text("Управляющий API недоступен",exact=True)).to_be_visible()
        page.unroute(url)
        valid={"mode":"offline_paper","live_trading":False,"available":True,"paused":True,"halted":False,"worker_alive":True,"flat":True,"shutdown_requested":False}
        page.route(url,lambda route:route.fulfill(json=valid))
        page.route("**/api/engine/paper/control/start",lambda route:route.fulfill(json=valid))
        page.reload()
        expect(page.get_by_role("button",name="Разрешить входы")).to_be_enabled()
        page.once("dialog",lambda dialog:dialog.accept())
        page.get_by_role("button",name="Разрешить входы").click()
        expect(page.get_by_text("Результат не подтверждён. Проверьте состояние перед повтором.",exact=True)).to_be_visible()
        page.unroute_all()
        # Mock only validation summaries and optimizer response. Changing the
        # reserve must invalidate the displayed allocation, not relabel old weights.
        job_ids=["a"*32,"b"*32]
        jobs=[{"id":i,"status":"completed","instruments":[name],"risk_pct":"0.5","evaluation":None,"summary":{"mode":"scenario_only","result_sha256":"a"*64}} for i,name in zip(job_ids,("BTC-USDT","ETH-USDT"))]
        jobs.append({"id":"c"*32,"status":"completed","instruments":["SOL-USDT"],"risk_pct":"0.5","evaluation":"holdout","summary":{"mode":"holdout_scenario","result_sha256":"b"*64}})
        jobs.append({"id":"e"*32,"status":"completed","instruments":["DOT-USDT"],"risk_pct":"0.5","evaluation":None,"summary":{"mode":"scenario_only","result_sha256":"invalid"}})
        page.route("**/api/jobs",lambda route:route.fulfill(json=jobs))
        page.route("**/api/portfolios/optimize",lambda route:route.fulfill(json={"names":job_ids,"weights":[.5,.5],"capital_weights":[.4,.4],"reserve":.2,"correlation":[[1,.2],[.2,1]],"risk_contributions":[.5,.5],"converged":True,"return_pct":2,"max_drawdown":.01,"sharpe":1.1,"days":30}))
        page.get_by_role("navigation",name="Разделы").get_by_role("link",name="Портфели",exact=True).click()
        page.get_by_role("checkbox",name="BTC-USDT · 0.5% · aaaaaaaa").check()
        page.get_by_role("checkbox",name="ETH-USDT · 0.5% · bbbbbbbb").check()
        expect(page.get_by_role("checkbox",name="SOL-USDT · 0.5% · cccccccc")).to_have_count(0)
        expect(page.get_by_role("checkbox",name="DOT-USDT · 0.5% · eeeeeeee")).to_have_count(0)
        # A successful HTTP response for a different portfolio must not render.
        wrong_url="**/api/portfolios/optimize"
        page.route(wrong_url,lambda route:route.fulfill(json={"names":[job_ids[0],"d"*32],"weights":[.5,.5],"capital_weights":[.4,.4],"reserve":.2,"correlation":[[1,.2],[.2,1]],"risk_contributions":[.5,.5],"converged":True,"return_pct":2,"max_drawdown":.01,"sharpe":1.1,"days":30}))
        page.get_by_role("button",name="Рассчитать веса").click()
        expect(page.get_by_text("Ошибка расчёта",exact=True)).to_be_visible()
        expect(page.get_by_text("aaaaaaaa · 40.00% капитала · 40.00 USDT",exact=True)).to_have_count(0)
        page.unroute(wrong_url)
        page.route(wrong_url,lambda route:route.fulfill(json={"names":job_ids,"weights":[.5,.5],"capital_weights":[.4,.4],"reserve":.2,"correlation":[[1,.2],[.2,1]],"risk_contributions":[.5,.5],"converged":True,"return_pct":2,"max_drawdown":.01,"sharpe":1.1,"days":30}))
        page.get_by_role("button",name="Рассчитать веса").click()
        expect(page.get_by_text("aaaaaaaa · 40.00% капитала · 40.00 USDT",exact=True)).to_be_visible()
        page.get_by_role("slider").press("ArrowRight")
        expect(page.get_by_text("Резерв изменён. Рассчитайте веса повторно.",exact=True)).to_be_visible()
        expect(page.get_by_text("aaaaaaaa · 40.00% капитала · 40.00 USDT",exact=True)).to_have_count(0)
        page.unroute_all()
        page.get_by_role("navigation",name="Разделы").get_by_role("link",name="Исследования",exact=True).click()
        page.get_by_label("Название",exact=True).fill("Browser synthetic")
        page.get_by_label("Объект",exact=True).select_option("momentum")
        for a in ("ETH","SOL","BNB","XRP","DOT","LINK"):
            page.get_by_role("button",name=a,exact=True).click()
        page.get_by_role("button",name="SWAP",exact=True).click()
        page.get_by_role("button",name="SPOT",exact=True).click()
        for f in ("15m","1H","4H","1Dutc"):
            page.get_by_role("button",name=f,exact=True).click()
        for risk in ("0.25","1","1.5","2"):
            page.get_by_role("button",name=risk,exact=True).click()
        for label,value in (("Начало","2025-01-01"),("Начало валидации","2025-01-03"),("Начало независимого теста","2025-01-04"),("Конец (не включительно)","2025-01-05")):
            page.get_by_label(label,exact=True).fill(value)
        with page.expect_response(lambda r:r.url.endswith("/api/experiments") and r.request.method=="POST") as saved:
            page.get_by_role("button",name="Сохранить эксперимент",exact=True).click()
        assert saved.value.status==201,saved.value.text()
        experiment=saved.value.json()["id"]
        with page.expect_response(lambda r:r.url.endswith("/run") and r.request.method=="POST") as queued:
            page.get_by_role("button",name="Поставить в очередь Walk-forward",exact=True).click()
        assert queued.value.status==202,queued.value.text()
        ident=queued.value.json()["id"]
        expect(page.get_by_role("img",name="Капитал сценария")).to_be_visible(timeout=90000)
        response=page.request.get(BASE+"/api/jobs")
        job=next(j for j in response.json() if j["id"]==ident)
        assert job["experiment_id"]==experiment and job["status"]=="completed",job
        assert Decimal(job["summary"]["final"])==100 and Decimal(job["summary"]["max_dd"])==0,job
        assert job["summary"]["selected_folds"]==0 and job["summary"]["folds"]==1,job
        assert job["progress"]["done"]==job["progress"]["total"],job
        page.get_by_role("button",name="Журнал",exact=True).click()
        expect(page.get_by_text("completed",exact=False).first).to_be_visible()
        assert page.request.get(BASE+"/api/health").json()["trading_enabled"] is False
        page.set_viewport_size({"width":390,"height":844})
        expect(page.get_by_role("heading",level=1,name="Исследования")).to_be_visible()
        expect(page.get_by_role("img",name="Капитал сценария")).to_be_visible()
        # A failed queue refresh must preserve visible observations but disable actions.
        page.route("**/api/jobs",lambda route:route.fulfill(status=503,json={"detail":"unavailable"}))
        expect(page.get_by_text("Очередь недоступна. Последние данные могут быть устаревшими; команды заблокированы.",exact=True)).to_be_visible(timeout=20000)
        expect(page.get_by_role("button",name="Журнал",exact=True).first).to_be_disabled()
        expect(page.get_by_role("img",name="Капитал сценария")).to_be_visible()
        page.unroute("**/api/jobs")
        expect(page.get_by_role("button",name="Журнал",exact=True).first).to_be_enabled(timeout=20000)
        expect(page.get_by_text("Очередь недоступна. Последние данные могут быть устаревшими; команды заблокированы.",exact=True)).to_have_count(0)
        assert not errors,errors
        browser.close()
        print("Browser E2E passed: seven routes, form submission, real worker, result graph, mobile viewport.")

if __name__=="__main__":run()
