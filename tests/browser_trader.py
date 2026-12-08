"""Disposable canonical trader stack acceptance; synthetic fixtures only.

Requires the explicitly started local_v20 stack, Docker and Playwright. A fresh
heartbeat proves process liveness, never 24-hour operation or live market data.
"""
import base64
from decimal import Decimal, localcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.local_v20 import ROOT, REFERENCE_SERVICES, compose, running_services

BASE="http://127.0.0.1:8000"
AUTH="Basic "+base64.b64encode(("research:"+os.environ["TERMINAL_PASSWORD"]).encode()).decode()
FENCES=("execution_allowed","real_money","leverage","live_orders","network")
LEDGER_KEYS=("engine","source","execution_mode","cursor_ts","last_quote_s","orders",
             "equity_eur","cash_eur","marked_exposure_eur","initial_eur","realized_eur",
             "unrealized_eur","fees_eur","slippage_eur","kill")

# Inspect the same mounted database through a read-only connection. No raw file,
# credentials, or non-synthetic data are copied into acceptance artifacts.
PROBE="""
import json,os,stat,time
from pathlib import Path
from trader import engine,store
path=Path('/data/trader/trader.db.heartbeat.json')
assert not path.is_symlink()
info=path.stat()
assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)==0o600
assert info.st_uid==os.geteuid() and stat.S_IMODE(path.parent.stat().st_mode)==0o700
heartbeat=json.loads(path.read_text())
assert type(heartbeat['updated_at']) is int
assert 0<=time.time()-heartbeat['updated_at']<=180
assert heartbeat['source']=='synthetic_fixture'
assert heartbeat['mode']=='fixture_complete' and heartbeat['connected_live'] is False
assert type(heartbeat['pid']) is int and heartbeat['pid']>0
os.kill(heartbeat['pid'],0)
db=store.Store('/data/trader/trader.db',readonly=True)
try:
    cursor,state=db.load()
    assert db.db.execute('SELECT COUNT(*) FROM state').fetchone()[0]==1
    assert cursor==state['cursor_ts'] and state['quote_due'] is False
    view=engine.view(db)
    assert state['portfolio']['orders']==view['orders']
    pending_kill=sum(kind=='kill' for _,kind,_ in db.pending_controls())
    session={key:view[key] for key in LEDGER_KEYS}
finally:db.close()
print(json.dumps({'heartbeat':heartbeat,'heartbeat_mtime_ns':info.st_mtime_ns,
                  'heartbeat_mode':'0600','single_state_row':True,
                  'pending_kill':pending_kill,'session':session}))
""".replace("LEDGER_KEYS",repr(LEDGER_KEYS))


def get(path,auth=True):
    request=urllib.request.Request(BASE+path,headers={"Authorization":AUTH} if auth else {})
    with urllib.request.urlopen(request,timeout=10) as response:return json.load(response)


def assert_fences(value):
    for key in FENCES:assert value.get(key) is False,(key,value.get(key))


def ledger(value):
    return {key:value[key] for key in LEDGER_KEYS}


def status():
    response=get("/api/trader/status")
    assert response["configured"] is True
    assert_fences(response)
    session=response["session"]
    assert_fences(session)
    assert session["engine"]=="sklubs-autonomous-paper-1"
    assert session["source"]=="synthetic_fixture"
    assert session["execution_mode"]=="bid_ask_fixture"
    assert session["orders"]>0 and session["feed"]["connected_live"] is False
    with localcontext(prec=50):
        equity=Decimal(session["equity_eur"])
        assert equity==Decimal(session["cash_eur"])+Decimal(session["marked_exposure_eur"])
        assert equity==sum((Decimal(session[k]) for k in ("initial_eur","realized_eur","unrealized_eur")),Decimal(0))
    return session


def completed_probe(after_mtime_ns=None):
    deadline=time.monotonic()+120
    last_error=None
    while time.monotonic()<deadline:
        try:
            result=json.loads(compose(ROOT,"exec","-T","trader","python","-c",PROBE,timeout=15))
            if after_mtime_ns is None or result["heartbeat_mtime_ns"]>after_mtime_ns:return result
            last_error="heartbeat not republished after restart"
        except (subprocess.SubprocessError,json.JSONDecodeError) as exc:
            last_error=type(exc).__name__
        time.sleep(2)
    raise AssertionError("No fresh private fixture_complete heartbeat: "+str(last_error))


def only_canonical_runtime():
    active=running_services(ROOT)
    assert "trader" in active and not active.intersection(REFERENCE_SERVICES),sorted(active)
    return sorted(active)


def main():
    try:
        get("/api/trader/status",auth=False)
    except urllib.error.HTTPError as exc:
        assert exc.code==401
    else:raise AssertionError("Anonymous trader access was accepted")

    active=only_canonical_runtime()
    before_probe=completed_probe()
    before=status()
    assert ledger(before)==before_probe["session"]
    assert before_probe["pending_kill"]==0

    # Restart the sole trading process, retaining its named volume and ledger.
    compose(ROOT,"restart","--timeout","10","trader",timeout=90)
    after_probe=completed_probe(after_mtime_ns=before_probe["heartbeat_mtime_ns"])
    after=status()
    assert ledger(after)==ledger(before)==after_probe["session"]
    only_canonical_runtime()

    captures=[]
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch()
        page=browser.new_page(viewport={"width":1440,"height":900},reduced_motion="reduce")
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(BASE,wait_until="networkidle")
        page.get_by_label("Utilisateur").fill("research")
        page.get_by_label("Mot de passe").fill(os.environ["TERMINAL_PASSWORD"])
        page.get_by_role("button",name="Connexion",exact=True).click()
        expect(page.get_by_text("Connecté · recherche uniquement")).to_be_visible(timeout=90000)
        page.get_by_role("link",name="Centre de contrôle",exact=True).click()
        nav=page.get_by_role("navigation",name="Modules de recherche")
        expect(nav.get_by_role("button")).to_have_count(21)
        expect(nav.get_by_role("button",name="Autonomous Trader",exact=True)).to_have_attribute("aria-pressed","true")
        expect(nav.get_by_role("button",name="Référence d’exécution V20",exact=True)).to_have_count(1)
        expect(nav.get_by_role("button",name="Autonomous Trader V20",exact=True)).to_have_count(0)
        cockpit=page.get_by_role("region",name="Autonomous Trader",exact=True)
        heading=cockpit.get_by_role("heading",name="Autonomous Trader",exact=True)
        expect(heading).to_be_visible()
        expect(cockpit.get_by_text("Capital réel 0 € · aucun ordre réel",exact=True)).to_be_visible()
        expect(cockpit.get_by_text("bid/ask synthétiques · aucune cotation réelle",exact=False)).to_be_visible(timeout=30000)
        orders=cockpit.locator(".qm-card").filter(has_text="Ordres fictifs").locator("span")
        expect(orders).to_have_text(str(after["orders"]),timeout=10000)

        for width,height in ((1440,900),(1024,768),(768,1024),(390,844),(360,800)):
            page.set_viewport_size({"width":width,"height":height})
            page.wait_for_function("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
            heading.scroll_into_view_if_needed()
            capture=f"trader-cockpit-{width}.png"
            page.screenshot(path=capture,animations="disabled")
            captures.append(capture)

        # A completed fixture has no next market event: acknowledgement of the
        # HTTP request must not be presented as a completed liquidation.
        page.once("dialog",lambda dialog:dialog.accept())
        with page.expect_response(lambda response:response.url.endswith("/api/trader/kill") and response.request.method=="POST") as received:
            cockpit.get_by_role("button",name="Arrêt d’urgence",exact=True).click()
        assert received.value.status==200
        recorded=received.value.json()
        assert recorded["recorded"] is True
        assert_fences(recorded)
        expect(cockpit.get_by_text("Arrêt d’urgence enregistré : appliqué au prochain événement de marché traité.",exact=True)).to_be_visible()
        assert not errors,errors
        page.get_by_role("button",name="Déconnexion",exact=True).click()
        expect(page.get_by_role("heading",name="Connexion privée")).to_be_visible()
        browser.close()

    final_probe=completed_probe()
    final=status()
    assert ledger(final)==ledger(before)==final_probe["session"]
    assert final_probe["pending_kill"]==1
    evidence={"source":"synthetic_fixture","engine":"trader","running_services":active,
              "single_ledger":True,"ledger":ledger(final),"restart_preserved_ledger":True,
              "anonymous_denied":True,"default_module":"Autonomous Trader","module_count":21,
              "heartbeat":"fresh","heartbeat_permissions":"0600","mode":"fixture_complete",
              "kill_request_recorded":True,"kill_pending_next_market_event":True,
              "captures":captures,"endurance_24h_tested":False,**{key:False for key in FENCES}}
    artifact=Path(os.environ.get("RUNNER_TEMP","/tmp"))/"trader-cockpit-evidence.json"
    artifact.write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf-8")
    print("TRADER_COCKPIT_OK",json.dumps(evidence))


if __name__=="__main__":main()
