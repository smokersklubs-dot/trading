import os,tempfile,unittest
from decimal import Decimal as D
from market_v20.fixtures import known_effect,fixture
from trader import config,market,store,engine,portfolio as pf,risk,news,decision as dm

def feed(series=None,name="demo-effect"):
    return market.Feed("synthetic_fixture",1440,series or (known_effect() if name=="demo-effect" else fixture()),"test")

class Base(unittest.TestCase):
    def setUp(self):self.dir=tempfile.mkdtemp()
    def session(self,f=None,name="t",**cfg):
        f=f or feed();st=store.Store(os.path.join(self.dir,name+".db"))
        return st,engine.Trader(st,f,config.build(f.source,1440,cfg))
    def fills(self,st):return [e for e in reversed(st.events(100000)) if e["kind"] in ("buy_fill","sell_fill")]

class PortfolioTests(unittest.TestCase):
    def test_exact_accounting_and_idempotent_orders(self):
        p=pf.new("10000");pf.mark(p,{"BTC":100.0,"ETH":10.0})
        b=pf.buy(p,"trend","BTC",100.0,D("500"),10,5,1)
        self.assertIsNotNone(b);self.assertLessEqual(D(b["cost"]),D("500"))
        self.assertIsNone(pf.buy(p,"trend","BTC",100.0,D("500"),10,5,1))   # same order id
        pf.mark(p,{"BTC":120.0,"ETH":10.0})
        s=pf.sell(p,"trend","BTC",120.0,10,5,2,"rule_exit")
        self.assertIsNone(pf.sell(p,"trend","BTC",120.0,10,5,2,"rule_exit"))
        self.assertEqual(D(p["cash"]),D("10000")+D(s["pnl"]));self.assertEqual(p["positions"],{})
        self.assertEqual(D(p["realized"]),D(s["pnl"]));self.assertEqual(p["orders"],2)
    def test_never_spends_more_than_cash(self):
        p=pf.new("10000");pf.mark(p,{"BTC":100.0,"ETH":10.0})
        b=pf.buy(p,"a","BTC",100.0,D("50000"),10,5,1)
        self.assertGreaterEqual(D(p["cash"]),0);self.assertLessEqual(D(b["cost"]),D("10000"))
    def test_reconciliation_detects_corruption(self):
        p=pf.new("10000");pf.mark(p,{"BTC":100.0,"ETH":10.0});pf.buy(p,"a","BTC",100.0,D("500"),10,5,1)
        p["cash"]=str(D(p["cash"])+1)
        with self.assertRaises(ValueError):pf.mark(p,{"BTC":100.0,"ETH":10.0})

class TraderTests(Base):
    def test_end_to_end_reconciles_and_reports(self):
        st,t=self.session();t.run()
        v=engine.view(st)
        self.assertEqual(D(v["equity_eur"]),D(v["initial_eur"])+D(v["realized_eur"])+D(v["unrealized_eur"]))
        self.assertEqual(D(v["equity_eur"]),D(v["cash_eur"])+D(v["marked_exposure_eur"]))
        self.assertEqual(v["orders"],v["stats"]["entries"]+v["stats"]["exits"])
        self.assertGreater(v["orders"],0);self.assertFalse(v["execution_allowed"]);self.assertFalse(v["real_money"])
        for s in st.snapshots():self.assertGreaterEqual(D(s["cash_eur"]),0);self.assertEqual(s["source"],"synthetic_fixture")
        days=st.report_days(400);self.assertGreater(len(days),200)
        r=st.report("daily",days[0]);self.assertNotEqual(r["data_status"],"no_data");self.assertEqual(r["missing"],[])
        ids=[e["order_id"] for e in self.fills(st)];self.assertEqual(len(ids),len(set(ids)))
        # every buy happens at the open AFTER the bar that produced the signal
        for e in self.fills(st):
            if e["kind"]=="buy_fill":self.assertLess(e["decision_basis_ts"],e["ts"])

    def test_zero_selection_stays_in_cash(self):
        st,t=self.session(feed(name="demo-mixed"));t.run()
        v=engine.view(st)
        if not v["selection"]:
            self.assertEqual(v["orders"],0);self.assertEqual(D(v["equity_eur"]),D("10000"))
        self.assertEqual(v["learning"]["mode"],"propose")

    def test_restart_resumes_identically(self):
        st1,t1=self.session(name="a");t1.run()
        st2,t2=self.session(name="b");t2.run(100);st2.close()
        st2=store.Store(os.path.join(self.dir,"b.db"));t2=engine.Trader(st2,feed())
        self.assertFalse(t2.step(t2.state["cursor_index"]))          # already processed bar is a no-op
        t2.run()
        v1,v2=engine.view(st1),engine.view(st2)
        for k in ("equity_eur","cash_eur","orders","realized_eur","selection","positions"):self.assertEqual(v1[k],v2[k],k)
        self.assertEqual([e["order_id"] for e in self.fills(st1)],[e["order_id"] for e in self.fills(st2)])

    def test_no_lookahead_future_bars_do_not_change_past_decisions(self):
        a=known_effect();b=known_effect();k=250
        for s in b:b[s]=b[s][:k]+[(r[0],r[1]*3,r[2]*3,r[3]*3,r[4]*3,r[5]) for r in b[s][k:]]
        st1,t1=self.session(feed(a),name="a");t1.run()
        st2,t2=self.session(feed(b),name="b");t2.run()
        cut=a["BTC"][k][0]
        f1=[e["order_id"] for e in self.fills(st1) if e["ts"]<=cut];f2=[e["order_id"] for e in self.fills(st2) if e["ts"]<=cut]
        self.assertEqual(f1,f2);self.assertTrue(f1)

    def test_kill_switch_flattens_and_blocks_then_resume(self):
        st,t=self.session();t.run(30)
        st.request("kill");t.run(1)
        self.assertEqual(engine.view(st)["positions"],[]);self.assertTrue(t.state["kill"])
        t.run(20)
        self.assertEqual(engine.view(st)["positions"],[])
        self.assertIn("operator_kill_switch",t.state["stats"]["refusals"])
        st.request("resume");t.run()
        self.assertFalse(t.state["kill"]);self.assertGreater(t.state["stats"]["entries"],0)

    def test_drawdown_halt_latches(self):
        s=known_effect();k=201                                         # fictional crash: closes halve from bar k
        for x in s:s[x]=s[x][:k]+[(r[0],r[1]*.5 if i else r[1],r[2]*.5 if i else r[2],r[3]*.5,r[4]*.5,r[5]) for i,r in enumerate(s[x][k:])]
        st,t=self.session(feed(s),drawdown_halt="0.02");t.run()
        halts=[e for e in st.events(100000) if e["kind"]=="global_halt"]
        self.assertEqual(len(halts),1);self.assertEqual(t.state["halt"],"global_drawdown")
        after=[e for e in self.fills(st) if e["kind"]=="buy_fill" and e["ts"]>halts[0]["ts"]]
        self.assertEqual(after,[]);self.assertEqual(engine.view(st)["positions"],[])

    def test_gap_exits_and_waits_for_contiguous_history(self):
        s=known_effect()
        for k in s:s[k]=s[k][:200]+s[k][203:]                       # three missing days, never filled
        st,t=self.session(feed(s));t.run()
        gaps=[e for e in st.events(100000) if e["kind"]=="data_gap"];self.assertEqual(len(gaps),1)
        self.assertEqual(gaps[0]["missing_seconds"],3*86400)
        g=gaps[0]["ts"];n=13                                           # largest selected window 12 (+1)
        early=[e for e in self.fills(st) if e["kind"]=="buy_fill" and g<=e["ts"]<g+n*86400]
        self.assertEqual(early,[])

    def test_news_block_refuses_entries(self):
        f=feed();ts=[f.ts(i) for i in range(len(f))]
        recs=[(t,("security_incident",),"fictional","fed") for t in ts]
        st=store.Store(os.path.join(self.dir,"n.db"));t=engine.Trader(st,f,config.build(f.source,1440),recs);t.run(60)
        self.assertEqual(t.state["stats"]["entries"],0);self.assertIn("news_risk:security_incident",t.state["stats"]["refusals"])
        self.assertIsNone(news.block(None,["x"],24,0));self.assertIsNone(news.block(recs,["security_incident"],24,ts[0]-10))

    def test_learning_propose_vs_auto_paper(self):
        st,t=self.session(feed(name="demo-mixed"),name="p",learning_mode="propose",learning_every_days=10);t.run()
        props=[e for e in st.events(100000) if e["kind"]=="learning_run"];self.assertTrue(props)
        self.assertFalse([e for e in st.events(100000) if e["kind"]=="selection_applied"])
        st2,t2=self.session(feed(),name="q",learning_mode="auto_paper",learning_every_days=10);t2.run()
        runs=[e for e in st2.events(100000) if e["kind"]=="learning_run"];self.assertTrue(runs)
        for e in runs:
            if e["window"]:self.assertLess(e["window"][1],e["ts"]+1)        # trained only on closed past bars

    def test_decisions_journaled_and_no_same_bar_reentry(self):
        st,t=self.session();t.run()
        ev=list(reversed(st.events(10**7)))
        dec=[e for e in ev if e["kind"]=="decision"]
        self.assertTrue(dec)
        self.assertEqual({e["intent"] for e in dec}-{"buy","sell","hold","abstain"},set())
        for e in dec:
            self.assertLess(e["decision_basis_ts"],e["ts"]);self.assertIsNone(e["expected_net_return"])
            self.assertEqual(e["forecast_status"],"not_calibrated")
        buys=sum(1 for e in ev if e["kind"]=="buy_fill");intents=sum(1 for e in dec if e["intent"]=="buy")
        refused=sum(1 for e in ev if e["kind"]=="refused");self.assertEqual(intents,buys+refused)
        by_ts={}
        for e in ev:
            if e["kind"] in ("buy_fill","sell_fill"):by_ts.setdefault((e["ts"],e["symbol"]),set()).add(e["kind"])
        self.assertFalse([k for k,v in by_ts.items() if v=={"buy_fill","sell_fill"}])

    def test_changed_processed_history_is_refused(self):
        st,t=self.session();t.run(40);cut=t.state["cursor_index"];st.close()
        b=known_effect();b["ETH"][cut-3]=tuple(list(b["ETH"][cut-3][:4])+[b["ETH"][cut-3][4]*1.01,b["ETH"][cut-3][5]])
        with self.assertRaises(ValueError):engine.Trader(store.Store(os.path.join(self.dir,"t.db")),feed(b))
        b=known_effect();b["ETH"][cut+5]=tuple(list(b["ETH"][cut+5][:4])+[b["ETH"][cut+5][4]*1.01,b["ETH"][cut+5][5]])
        engine.Trader(store.Store(os.path.join(self.dir,"t.db")),feed(b))   # future bars may still arrive/change

    def test_weekly_and_monthly_reports(self):
        st,t=self.session();t.run()
        w=st.report_days(400,"weekly");m=st.report_days(400,"monthly")
        self.assertTrue(w);self.assertTrue(m)
        import datetime as dt
        self.assertTrue(all(dt.date.fromisoformat(d).isoweekday()==7 for d in w))
        self.assertEqual(st.report("monthly",m[-1])["kind"],"monthly")

    def test_decision_context_reads_closed_bars_only(self):
        a=known_effect();i=200
        r=dm.regime(a["BTC"],i,1440,500);v=dm.vol_ratio(a["BTC"],i,500);c=dm.correlation(a["BTC"],a["ETH"],i,500)
        for k in range(i,len(a["BTC"])):
            for x in ("BTC","ETH"):a[x][k]=tuple([a[x][k][0]]+[y*5 for y in a[x][k][1:5]]+[a[x][k][5]])
        self.assertEqual((r,v,c),(dm.regime(a["BTC"],i,1440,500),dm.vol_ratio(a["BTC"],i,500),dm.correlation(a["BTC"],a["ETH"],i,500)))
        self.assertIsNone(dm.vol_ratio(a["BTC"],i,50));self.assertIsNone(dm.regime(a["BTC"],i,1440,10))

    def test_volatility_correlation_and_regime_refusals(self):
        cfg=config.build("synthetic_fixture",1440)
        s={"portfolio":pf.new("10000"),"kill":False,"halt":None,"daily_block":False,
           "bots":{"trend":{"status":"active"}}}
        self.assertIsNone(risk.entry_refusal(s,cfg,"trend","BTC",None,True,{}))
        self.assertEqual(risk.entry_refusal(s,cfg,"trend","BTC",None,True,{"vol_ratio":{"BTC":3.0}}),"excessive_volatility")
        self.assertEqual(risk.entry_refusal(s,cfg,"trend","BTC",None,True,{"regime_unfavourable":True}),"regime_unfavourable")
        p=s["portfolio"];p["positions"]["x:ETH"]={"bot":"x","symbol":"ETH","qty":"42","basis":"4200"};p["marks"]={"ETH":"100","BTC":"100"};p["cash"]="5800"
        self.assertEqual(risk.entry_refusal(s,cfg,"trend","BTC",None,True,{"correlation":0.9}),"correlated_exposure")
        self.assertIsNone(risk.entry_refusal(s,cfg,"trend","BTC",None,True,{"correlation":0.5}))
        ev={"regime_bars":{"bear":40,"bull":10},"regime_bar_bps":{"bear":-3.0,"bull":-9.0}}
        self.assertTrue(dm.regime_unfavourable(ev,"bear",30));self.assertFalse(dm.regime_unfavourable(ev,"bull",30))
        self.assertFalse(dm.regime_unfavourable(ev,"range",30));self.assertFalse(dm.regime_unfavourable(None,"bear",30))

    def test_view_exposes_evidence_market_and_unconnected_feed(self):
        st,t=self.session();t.run(60);v=engine.view(st)
        self.assertFalse(v["feed"]["connected_live"]);self.assertEqual(v["feed"]["mode"],"synthetic_fixture")
        self.assertIn("regime",v["market"])
        for b in v["bots"]:
            if b["variant"]:self.assertEqual(b["evidence"]["basis"],"in_sample_development_window")
        buys=[e for e in st.events(10**6,kinds=("decision",)) if e["intent"]=="buy"]
        self.assertTrue(buys)
        for e in buys:self.assertEqual(e["size_eur"],e["max_loss_eur"]);self.assertIn("next open",e["exit_plan"])

    def test_scanner_detects_crash_and_journals_response(self):
        a=known_effect();k=300
        for x in ("BTC","ETH"):
            r=a[x][k];c=r[4]*0.8
            a[x][k]=(r[0],r[1],r[2],min(r[3],c),c,r[5]*6)
        hits,info=dm.scan(a["BTC"],k+1,10**6)
        self.assertIn("sharp_drop",hits);self.assertIn("volume_spike",hits);self.assertEqual(info["bar_ts"],a["BTC"][k][0])
        self.assertEqual(dm.scan(a["BTC"],k,10**6)[0],[])          # the crash bar is not visible before it closes
        st,t=self.session(feed(a));t.run()
        ops=[e for e in st.events(10**6,kinds=("opportunity",)) if e["bar_ts"]==a["BTC"][k][0]]
        self.assertEqual({e["symbol"] for e in ops},{"BTC","ETH"})
        for e in ops:
            self.assertEqual(e["ts"],a["BTC"][k+1][0]);self.assertIn("sharp_drop",e["signals"])
            self.assertIn(e["response"],("paper_buy","refused","no_strategy_entry_signal","not_filled"))
        self.assertGreaterEqual(engine.view(st)["stats"]["opportunities"],2)

    def test_dockerfile_ships_every_trader_module(self):
        import pathlib
        d=pathlib.Path(__file__).resolve().parents[1]/"Dockerfile";text=d.read_text(encoding="utf-8")
        for m in sorted(pathlib.Path(d.parent,"trader").glob("*.py")):self.assertIn("trader/"+m.name,text)

    def test_session_never_mixes_sources(self):
        st,t=self.session();t.run(5);st.close()
        st=store.Store(os.path.join(self.dir,"t.db"))
        other=market.Feed("historical_replay",1440,known_effect(),"x")
        with self.assertRaises(ValueError):engine.Trader(st,other)

    def test_drift_disables_bot(self):
        s={"portfolio":pf.new("10000"),"bots":{"trend":{"status":"active","realized":"0","closed":0,"wins":0,"losses":0,"consecutive_losses":0,"disabled_reason":None}}}
        cfg=config.build("synthetic_fixture",1440,{"max_consecutive_losses":2});ev=[]
        for _ in range(2):risk.after_trade(s,cfg,{"bot":"trend","pnl":"-1"},ev)
        self.assertEqual(s["bots"]["trend"]["status"],"disabled");self.assertEqual(ev[-1]["reason"],"drift_consecutive_losses")

    def test_config_requires_costs_for_reviewed_data(self):
        with self.assertRaises(ValueError):config.build("historical_replay",1440)
        with self.assertRaises(ValueError):config.build("synthetic_fixture",1440,{"initial_eur":"50000"})
        c=config.build("historical_replay",60,{"fee_bps":26,"slippage_bps":5,"cost_reference":"operator fee schedule"})
        self.assertEqual(c["interval_min"],60)

class QuoteExecutionTests(Base):
    """Quote-based execution merged from market_v20.paper_stream into the single trader runtime."""
    def qsession(self,quotes="synthetic",name="q",**cfg):
        f=feed()
        if quotes=="synthetic":market.synthetic_quotes(f)
        elif quotes is not None:market.attach_quotes(f,quotes,"test")
        return self.session(f,name=name,fill_model="quote",**cfg)

    def test_fills_on_ask_and_bid_with_spread_and_reconciles(self):
        st,t=self.qsession();t.run();f=t.feed
        fills=self.fills(st);self.assertTrue(fills)
        by_ts={f.ts(i):i for i in range(len(f))}
        for e in fills:
            self.assertEqual(e["fill_model"],"quote");self.assertGreaterEqual(e["quote_observed_s"],e["ts"])
            q=f.quotes[e["ts"]][e["symbol"]];o=f.series[e["symbol"]][by_ts[e["ts"]]][1]
            if e["kind"]=="buy_fill":
                self.assertEqual(D(e["price"]),pf.dec(q["ask"])*(1+D(5)/10000));self.assertGreater(D(e["price"]),pf.dec(o))
            else:
                self.assertEqual(D(e["price"]),pf.dec(q["bid"])*(1-D(5)/10000));self.assertLess(D(e["price"]),pf.dec(o))
        v=engine.view(st)
        self.assertEqual(D(v["equity_eur"]),D(v["initial_eur"])+D(v["realized_eur"])+D(v["unrealized_eur"]))
        self.assertEqual(v["execution"]["fill_model"],"quote")

    def test_spread_costs_more_than_bar_open_fills(self):
        st1,t1=self.session(name="open");t1.run()
        st2,t2=self.qsession(name="quote");t2.run()
        self.assertEqual(t1.state["selection"],t2.state["selection"])
        self.assertLess(D(engine.view(st2)["equity_eur"]),D(engine.view(st1)["equity_eur"]))

    def test_no_quote_means_no_trade_never_bar_open(self):
        st,t=self.qsession(quotes=None);t.run()
        v=engine.view(st)
        self.assertEqual(v["orders"],0);self.assertEqual(D(v["equity_eur"]),D("10000"))
        self.assertIn("no_quote",v["stats"]["refusals"])

    def test_stale_and_early_quotes_are_refused(self):
        f=feed();market.synthetic_quotes(f)
        stale=[{"bar_ts":k,**{**q,"observed_s":k+500}} for k,q in f.quotes.items()]
        st,t=self.qsession(quotes=stale,name="stale");t.run()
        self.assertEqual(engine.view(st)["orders"],0);self.assertIn("stale_quote",engine.view(st)["stats"]["refusals"])
        early=[{"bar_ts":k,**{**q,"observed_s":k-1}} for k,q in f.quotes.items()]
        st,t=self.qsession(quotes=early,name="early");t.run()
        self.assertEqual(engine.view(st)["orders"],0);self.assertIn("quote_before_decision",engine.view(st)["stats"]["refusals"])

    def test_depth_caps_entries_and_defers_exits(self):
        f=feed();market.synthetic_quotes(f)
        thin=[{"bar_ts":k,**{**q,"BTC":{**q["BTC"],"ask_qty":1e-6},"ETH":{**q["ETH"],"ask_qty":1e-6}}} for k,q in f.quotes.items()]
        st,t=self.qsession(quotes=thin,name="thin");t.run()
        self.assertEqual(engine.view(st)["orders"],0);self.assertIn("insufficient_ask_depth",engine.view(st)["stats"]["refusals"])
        # Deep book until positions exist, then no bid depth: exits are deferred, positions stay marked.
        st,t=self.qsession(name="defer")
        while not t.state["portfolio"]["positions"]:t.run(1)
        for k,q in t.feed.quotes.items():
            if k>t.state["cursor_ts"]:
                for sym in ("BTC","ETH"):q[sym]["bid_qty"]=1e-6
        t.run()
        held=t.state["portfolio"]["positions"];deferred=[e for e in st.events(100000) if e["kind"]=="exit_deferred"]
        self.assertTrue(held);self.assertTrue(deferred)
        self.assertTrue(all(e["reason"]=="insufficient_bid_depth" for e in deferred))
        self.assertEqual(engine.view(st)["execution"]["deferred_exits"],len(deferred))

    def test_quote_records_validated(self):
        f=feed()
        with self.assertRaises(ValueError):market.attach_quotes(f,[{"bar_ts":1},{"bar_ts":1}],"x")
        with self.assertRaises(ValueError):config.build("synthetic_fixture",1440,{"fill_model":"mid"})
        q,why=market.check_quote({"observed_s":10,"BTC":{"bid":2.0,"ask":1.0,"bid_qty":1.0,"ask_qty":1.0},
                                  "ETH":{"bid":1.0,"ask":1.0,"bid_qty":1.0,"ask_qty":1.0}},5,120)
        self.assertIsNone(q);self.assertEqual(why,"quote_values")

if __name__=="__main__":unittest.main()
