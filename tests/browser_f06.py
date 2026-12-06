"""Check deterministic audit UI, without external models or network."""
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
    page.get_by_role("button",name="AI Supervisor",exact=True).click()
    expect(page.get_by_text("Market Analyst",exact=True)).to_be_visible()
    expect(page.get_by_text("Modèle non connecté à cette interface.",exact=False)).to_be_visible()
    page.get_by_role("button",name="Calculer l’audit des 20 stratégies").click()
    expect(page.get_by_role("columnheader",name="Profit Factor",exact=True)).to_be_visible(timeout=90000)
    expect(page.locator("#control-center table tbody tr")).to_have_count(20)
    with page.expect_download() as downloaded:
        page.get_by_role("button",name="Exporter l’audit JSON").click()
    assert downloaded.value.suggested_filename=="sklubs-f06-audit.json"
    page.locator("#control-center").scroll_into_view_if_needed()
    page.screenshot(path="f06-ai-audit.png",animations="disabled")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1",timeout=10000)
    assert not errors,errors
    browser.close()
print("F06_BROWSER_OK six roles, deterministic 20-row audit, export and mobile layout")
