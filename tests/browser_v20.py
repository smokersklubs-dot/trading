"""Private disposable stack acceptance for the real V20 report path."""
import base64,json,os,time,urllib.request,urllib.error
from playwright.sync_api import sync_playwright,expect
BASE="http://127.0.0.1:8000"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
def get(path,auth=True):
    return json.load(urllib.request.urlopen(urllib.request.Request(BASE+path,headers={"Authorization":AUTH} if auth else {}),timeout=10))
try:
    get("/api/paper-v20/status",False)
    raise AssertionError("Anonymous access")
except urllib.error.HTTPError as e:assert e.code==401
deadline=time.monotonic()+90
while time.monotonic()<deadline:
    a=get("/api/paper-v20/status")
    if a["heartbeat"]=="fresh" and a["snapshot"]["status"]=="completed":break
    time.sleep(2)
else:raise AssertionError("No completed V20 report")
r=a["snapshot"]["report"];assert r["orders"]>4 and r["observations"]==300 and not r["live_orders"]
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={"width":1440,"height":900})
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(BASE,wait_until="networkidle")
    page.get_by_label("Utilisateur").fill("research");page.get_by_label("Mot de passe").fill(os.environ["TERMINAL_PASSWORD"])
    page.get_by_role("button",name="Connexion",exact=True).click()
    expect(page.get_by_text("Connecté · recherche uniquement")).to_be_visible(timeout=90000)
    page.get_by_role("button",name="Référence d’exécution V20",exact=True).click()
    cockpit=page.get_by_role("region",name="Cockpit V20")
    expect(cockpit.get_by_text("Replay terminé",exact=False)).to_be_visible(timeout=30000)
    expect(cockpit.get_by_text(str(r["orders"])+" ordres fictifs",exact=False)).to_be_visible()
    expect(cockpit.get_by_text("Journal des décisions et des exécutions")).to_be_visible()
    cockpit.get_by_role("button",name="Suspendre actualisation").click()
    expect(cockpit.get_by_role("button",name="Reprendre actualisation")).to_be_visible()
    cockpit.get_by_role("button",name="Reprendre actualisation").click()
    cockpit.scroll_into_view_if_needed()
    page.screenshot(path="v20-cockpit-desktop.png")
    for w,h in ((1024,768),(768,1024),(390,844),(360,800)):
        page.set_viewport_size({"width":w,"height":h})
        page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    page.screenshot(path="v20-cockpit-mobile.png")
    assert not errors,errors
    browser.close()
print("V20_COCKPIT_OK",json.dumps({"source":r["source"],"observations":r["observations"],"orders":r["orders"],"anonymous_denied":True,"live_orders":False}))
