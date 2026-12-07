"""V16 landing and common design/navigation acceptance against private stack."""
import os
from playwright.sync_api import sync_playwright,expect
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={"width":1440,"height":900},reduced_motion="reduce")
    errors=[];page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:8000",wait_until="networkidle")
    expect(page.locator(".sg-hero-copy h2")).to_contain_text("avant le risque")
    expect(page.get_by_role("heading",name="Connexion privée")).to_be_visible()
    expect(page.locator(".sg-capabilities article")).to_have_count(6)
    page.screenshot(path="v16-landing-desktop.png",animations="disabled",full_page=True)
    for width,height in [(1024,768),(768,1024),(390,844),(360,800)]:
        page.set_viewport_size({"width":width,"height":height})
        page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    page.screenshot(path="v16-landing-mobile.png",animations="disabled",full_page=True)
    page.set_viewport_size({"width":1440,"height":900})
    page.get_by_label("Utilisateur").fill("research")
    page.get_by_label("Mot de passe").fill(os.environ["TERMINAL_PASSWORD"])
    page.get_by_role("button",name="Connexion",exact=True).click()
    expect(page.get_by_text("Connecté · recherche uniquement")).to_be_visible(timeout=90000)
    page.get_by_role("link",name="Centre de contrôle",exact=True).click()
    nav=page.get_by_role("navigation",name="Modules de recherche")
    expect(nav.get_by_role("button")).to_have_count(18)
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--sg-primary').trim()")=="#A3E8B5"
    for label in ["Data Warehouse","Market Data Center","Opportunity Radar","Scalping Terminal","Day Trading Terminal","Bot Control Center","Execution Analytics","Real-Time Paper Trading","Autonomous Trader V20","Paper Trading","Portfolio Engine","Replay Studio","Strategy Marketplace","Experiment Manager","AI Research Center","AI Supervisor","Security Center","Release Acceptance"]:
        nav.get_by_role("button",name=label,exact=True).click()
        expect(nav.get_by_role("button",name=label,exact=True)).to_have_attribute("aria-pressed","true")
        page.wait_for_timeout(200)
        page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    expect(page.locator(".sg-release").get_by_text("Native HFT isolated",exact=True)).to_be_visible()
    expect(page.locator(".sg-release").get_by_text("Isolé",exact=True)).to_be_visible()
    page.locator("#control-center").scroll_into_view_if_needed()
    page.screenshot(path="v16-release-desktop.png",animations="disabled")
    nav.get_by_role("button",name="Real-Time Paper Trading",exact=True).click()
    expect(page.locator(".realtime-v15").get_by_text("Replay terminé",exact=False)).to_be_visible(timeout=90000)
    page.locator(".realtime-v15").scroll_into_view_if_needed()
    page.screenshot(path="v16-terminal-desktop.png",animations="disabled")
    for width,height in [(1024,768),(768,1024),(390,844),(360,800)]:
        page.set_viewport_size({"width":width,"height":height})
        page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    page.screenshot(path="v16-terminal-mobile.png",animations="disabled")
    page.get_by_role("button",name="Déconnexion",exact=True).click()
    expect(page.get_by_role("heading",name="Connexion privée")).to_be_visible()
    assert not errors,errors
    browser.close()
print("V16_BROWSER_OK landing, common tokens, 18 modules, five viewport sizes, release gates, logout")
