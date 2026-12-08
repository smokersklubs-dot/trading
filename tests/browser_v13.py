"""Authenticated UI using actual generated report, not a hand-authored mock."""
import os
from urllib.request import urlopen
from urllib.error import HTTPError
from playwright.sync_api import sync_playwright,expect
try:urlopen("http://127.0.0.1:8000/api/execution-v13/status",timeout=10)
except HTTPError as e:assert e.code==401
else:raise AssertionError("Private endpoint lacks authentication")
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
    page.get_by_role("button",name="Execution Analytics",exact=True).click()
    pane=page.locator(".execution-v13")
    expect(pane.get_by_text("Données synthétiques — aucune cotation réelle",exact=False)).to_be_visible(timeout=90000)
    expect(pane.locator("table").nth(0).locator("tbody tr")).to_have_count(3)
    expect(pane.locator("table").nth(1).locator("tbody tr")).to_have_count(8)
    page.get_by_label("Profil V13").select_option("limit_reference")
    expect(pane.get_by_text("Progression file",exact=True)).to_be_visible()
    page.get_by_label("Filtre V13").select_option("limit_reference")
    page.get_by_label("Filtre V13").select_option("all")
    pane.scroll_into_view_if_needed();page.screenshot(path="v13-execution-desktop.png",animations="disabled")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1",timeout=10000)
    pane.scroll_into_view_if_needed();page.screenshot(path="v13-execution-mobile.png",animations="disabled")
    assert not errors,errors
    browser.close()
print("V13_BROWSER_OK private report, execution comparison, eight bots, filters and mobile")
