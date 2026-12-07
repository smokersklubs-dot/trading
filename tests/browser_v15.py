"""Actual live-updating view of the synthetic V15 report."""
import os
from playwright.sync_api import sync_playwright,expect
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={"width":1440,"height":900},reduced_motion="reduce")
    errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:8000",wait_until="networkidle")
    page.get_by_label("Utilisateur").fill("research")
    page.get_by_label("Mot de passe").fill(os.environ["TERMINAL_PASSWORD"])
    page.get_by_role("button",name="Connexion",exact=True).click()
    expect(page.get_by_text("Connecté · recherche uniquement")).to_be_visible(timeout=90000)
    page.get_by_role("link",name="Centre de contrôle",exact=True).click()
    page.get_by_role("button",name="Real-Time Paper Trading",exact=True).click()
    pane=page.locator(".realtime-v15")
    expect(pane.get_by_text("Données synthétiques — aucune cotation réelle",exact=False)).to_be_visible(timeout=90000)
    expect(pane.get_by_text("Replay terminé",exact=False)).to_be_visible()
    expect(pane.locator(".v15-timeframes section")).to_have_count(6)
    expect(pane.locator("table").first.locator("tbody tr")).to_have_count(4)
    expect(pane.get_by_role("progressbar")).to_have_attribute("value","32402")
    pane.scroll_into_view_if_needed();page.screenshot(path="v15-paper-desktop.png",animations="disabled")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1",timeout=10000)
    pane.scroll_into_view_if_needed();page.screenshot(path="v15-paper-mobile.png",animations="disabled")
    assert not errors,errors
    browser.close()
print("V15_BROWSER_OK heartbeat, four bots, six timeframes, replay progress, mobile")
