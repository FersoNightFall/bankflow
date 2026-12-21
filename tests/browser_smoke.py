"""Необязательная проверка интерфейса через Playwright и Chromium."""

import os
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from bank.server import create_server


@contextmanager
def running(folder, demo):
    with create_server(
        folder / ("demo.sqlite3" if demo else "empty.sqlite3"), 0, demo
    ) as srv:
        worker = threading.Thread(target=srv.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{srv.server_port}/"
        finally:
            srv.shutdown()
            worker.join()


def check(page):
    page.set_default_timeout(4500)
    e = page.locator

    def click(key):
        e(f'button[data-act="{key}"]:visible').first.click()

    def submit():
        e("dialog [type=submit]").click()

    def close():
        page.keyboard.press("Escape")
        expect(e("dialog")).not_to_be_visible()

    def nav(view):
        if e("button[data-act=menu]").is_visible():
            click("menu")
        e(f'nav a[href="#{view}"]').click()
        expect(e("nav [aria-current]")).to_have_attribute("href", "#" + view)

    expect(e("h1")).to_have_text("Обзор отделения")
    click("switch")
    e("button[data-act=queue]").wait_for()
    e('tr[data-id="201"]').first.click()
    click("approve")
    submit()
    expect(e("dialog .item")).to_have_count(2)
    texts = ["".join(v.split()) for v in e("dialog .item").all_inner_texts()]
    assert "112500" in texts[0] and "49000" in texts[1], texts
    e("dialog .item").last.click()
    with page.expect_download() as download:
        e("dialog a[download]").click()
    assert "12500,00" in download.value.path().read_text("utf-8-sig")
    close()
    click("switch")
    click("new")
    e("[name=amount]").fill("2500,50")
    e("[name=note]").fill("Проверка из браузера")
    submit()
    expect(e("dialog")).to_contain_text("Проверка из браузера")
    click("cancel")
    submit()
    expect(e("dialog .intro")).to_contain_text("Отозвана")
    close()
    nav("clients")
    click("new-client")
    e("[name=name]").fill("Примеров Пётр")
    e("[name=phone]").fill("+7 000 090-00-01")
    submit()
    click("open")
    expect(e("select[name=client_id]")).to_have_value("33")
    submit()
    expect(e("dialog .details")).to_contain_text("Примеров Пётр")
    close()
    nav("home")
    click("switch")
    e("button[data-act=queue]").wait_for()
    e('tr[data-id="203"]').first.click()
    click("approve")
    submit()
    expect(e("dialog")).to_contain_text("СЧ-0031")
    close()
    nav("entries")
    e('[data-filter="account_id"]').select_option("2")
    expect(e("#results a[download]")).to_have_attribute(
        "href", "/api/entries.csv?account_id=2"
    )
    e("#search").fill("Волков")
    expect(e("#results a[download]")).to_have_count(0)
    expect(e("#results tr[data-act]").first).to_contain_text("Волков")
    nav("report")
    e("#period").select_option("30")
    expect(e('a[href*="report.csv"]')).to_have_attribute(
        "href", "/api/report.csv?days=30"
    )
    for width in (1366, 1024, 820, 390, 360):
        page.set_viewport_size({"width": width, "height": 850})
        for view in [
            "home",
            "requests",
            "clients",
            "accounts",
            "entries",
            "events",
            "report",
        ]:
            nav(view)
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), (width, view)
    nav("requests")
    e('[data-filter="status"]').select_option("pending")
    e('tr[data-id="200"]').first.click()
    click("reject")
    e("[name=reason]").fill("Нужна проверка документа")
    submit()
    expect(e("dialog")).to_contain_text("Нужна проверка документа")
    close()
    page.reload()
    expect(e('tr[data-id="200"]').first).to_contain_text("Отклонена")


def check_setup(page):
    page.set_default_timeout(4500)
    e = page.locator
    expect(e("h1")).to_have_text("Регистрация")
    e("[name=name]").fill("Учебный руководитель")
    e("[name=email]").fill("chief@example.test")
    e("[name=password]").fill("example-test-1")
    e("form button.primary").click()
    expect(e(".profile")).to_contain_text("Руководитель")
    expect(e("button[data-act=switch]")).to_have_count(0)
    e(".profile").click()
    e("[data-act=logout]").click()
    expect(e("h1")).to_have_text("Вход в систему")
    e("[name=email]").fill("chief@example.test")
    e("[name=password]").fill("example-test-1")
    e("form button.primary").click()
    expect(e(".profile")).to_contain_text("Руководитель")


def main():
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("BANKFLOW_CHROME"))
        for demo, scenario in [(True, check), (False, check_setup)]:
            with running(Path(folder), demo) as url:
                errors = []
                page = browser.new_page(
                    locale="ru-RU", viewport={"width": 1440, "height": 970}
                )
                page.on("pageerror", lambda error, log=errors: log.append(str(error)))
                page.goto(url)
                scenario(page)
                assert not errors, errors
                page.close()
                print(scenario.__name__, "OK")
        browser.close()


if __name__ == "__main__":
    main()
