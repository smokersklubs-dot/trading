"""Disposable browser acceptance of the actual archive-derived V10 report."""
import os
from urllib.request import urlopen
from urllib.error import HTTPError
from playwright.sync_api import sync_playwright,expect
try:urlopen("http://127.0.0.1:8000/api/scalping-v10/status",timeout=10)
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
    page.get_by_role("button",name="Scalping Terminal",exact=True).click()
    pane=page.locator(".scalping-v10")
    expect(pane.get_by_text("Données synthétiques — aucune cotation réelle",exact=False)).to_be_visible(timeout=90000)
    expect(pane.get_by_text("24",exact=True)).to_be_visible()
    expect(pane.locator(".v10-profile")).to_have_count(3)
    page.get_by_label("Profil V10").select_option("reference")
    expect(pane.locator("tbody tr").first).to_be_visible()
    assert all("Référence" in t for t in pane.locator("tbody tr").all_text_contents())
    page.get_by_label("État V10").select_option("closed")
    expect(pane.locator("tbody tr").first).to_be_visible()
    page.get_by_label("Profil V10").select_option("all")
    page.get_by_label("État V10").select_option("all")
    pane.scroll_into_view_if_needed();page.screenshot(path="v10-scalping-desktop.png",animations="disabled")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1",timeout=10000)
    pane.scroll_into_view_if_needed();page.screenshot(path="v10-scalping-mobile.png",animations="disabled")
    assert not errors,errors
    browser.close()
print("V10_BROWSER_OK authenticated scalping research, cost profiles, journal filters and mobile")
