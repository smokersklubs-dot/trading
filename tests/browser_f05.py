"""Warehouse browser flow against synthetic snapshots created by smoke_f05."""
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
    # Autonomous Trader is the default module since the single-robot consolidation: open the warehouse explicitly.
    page.get_by_role("button",name="Data Warehouse",exact=True).click()
    expect(page.get_by_role("heading",name="Data Warehouse · Versions immuables")).to_be_visible()
    page.get_by_role("checkbox",name="Comparer F05A",exact=False).check()
    page.get_by_role("checkbox",name="Comparer F05B",exact=False).check()
    page.get_by_role("button",name="Comparer les 20 stratégies").click()
    expect(page.get_by_text("180 bougies communes",exact=False)).to_be_visible(timeout=90000)
    expect(page.get_by_role("columnheader",name="F05A/USD",exact=False)).to_be_visible()
    expect(page.get_by_role("columnheader",name="F05B/USD",exact=False)).to_be_visible()
    expect(page.locator(".warehouse-view table").last.locator("tbody tr")).to_have_count(20)
    page.locator(".warehouse-view").scroll_into_view_if_needed()
    page.screenshot(path="f05-warehouse-desktop.png",animations="disabled")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1",timeout=10000)
    page.locator(".warehouse-view").scroll_into_view_if_needed()
    page.screenshot(path="f05-warehouse-mobile.png",animations="disabled")
    assert not errors,errors
    browser.close()
print("F05_BROWSER_OK warehouse catalog, selection, 20 strategy rows, responsive layout, no page errors")
