"""Check private monitoring UI on a disposable stack; no external agents or markets."""
import os
from playwright.sync_api import sync_playwright,expect
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={"width":1440,"height":900},reduced_motion="reduce")
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:8000",wait_until="networkidle")
    page.get_by_label("Utilisateur").fill("research")
    page.get_by_label("Mot de passe").fill(os.environ["TERMINAL_PASSWORD"])
    page.get_by_role("button",name="Connexion",exact=True).click()
    expect(page.get_by_text("Connecté · recherche uniquement")).to_be_visible(timeout=90000)
    page.get_by_role("link",name="Centre de contrôle",exact=True).click()
    page.get_by_role("button",name="Security Center",exact=True).click()
    expect(page.get_by_role("heading",name="Security & Reliability Center · F08")).to_be_visible()
    expect(page.get_by_text("Rôle : sklubs_app",exact=True)).to_be_visible(timeout=90000)
    expect(page.get_by_text("Ordres réels : désactivés",exact=True)).to_be_visible()
    expect(page.get_by_text("Non lancés",exact=True)).to_be_visible()
    page.locator("#control-center").scroll_into_view_if_needed()
    page.screenshot(path="f08-security-desktop.png",animations="disabled")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1",timeout=10000)
    page.locator("#control-center").scroll_into_view_if_needed()
    page.screenshot(path="f08-security-mobile.png",animations="disabled")
    assert not errors,errors
    browser.close()
print("F08_BROWSER_OK private monitoring, role identity, blocked feed and responsive layout")
