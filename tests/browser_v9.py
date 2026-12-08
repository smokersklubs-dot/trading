"""Disposable Chromium test against actual synthetic scanner journal summary."""
import os
from urllib.request import urlopen
from urllib.error import HTTPError
from playwright.sync_api import sync_playwright,expect
try:urlopen("http://127.0.0.1:8000/api/opportunity-v9/status",timeout=10)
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
    page.get_by_role("button",name="Opportunity Radar",exact=True).click()
    pane=page.locator(".opportunity-v9")
    expect(pane.get_by_text("Données synthétiques — aucune cotation réelle",exact=False)).to_be_visible(timeout=90000)
    expect(pane.get_by_text("ETH/USD : Dernière observation refusée",exact=True)).to_be_visible()
    page.get_by_label("Filtre décisions V9").select_option("candidate")
    expect(pane.locator("table").last.get_by_role("cell",name="Candidat",exact=True).first).to_be_visible()
    page.get_by_label("Filtre marché V9").select_option("ETH/USD")
    expect(pane.get_by_text("Aucune observation dans cet extrait.",exact=True)).to_be_visible()
    page.get_by_label("Filtre décisions V9").select_option("refused")
    expect(pane.locator("table").last.get_by_role("cell",name="Refusé",exact=True).first).to_be_visible()
    page.get_by_label("Filtre marché V9").select_option("all")
    pane.scroll_into_view_if_needed();page.screenshot(path="v9-radar-desktop.png",animations="disabled")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1",timeout=10000)
    pane.scroll_into_view_if_needed();page.screenshot(path="v9-radar-mobile.png",animations="disabled")
    assert not errors,errors
    browser.close()
print("V9_BROWSER_OK authenticated radar, candidate/refusal filters, synchronized ranking, responsive layout")
