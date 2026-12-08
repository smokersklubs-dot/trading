import React,{useEffect,useState,useRef} from 'react';
import Warehouse from './Warehouse.jsx';
import MarketDataV8 from './MarketDataV8.jsx';
import OpportunityV9 from './OpportunityV9.jsx';
import ScalpingV10 from './ScalpingV10.jsx';
import DayTradingV11 from './DayTradingV11.jsx';
import BotControlV12 from './BotControlV12.jsx';
import ExecutionV13 from './ExecutionV13.jsx';
import ResearchLabV14 from './ResearchLabV14.jsx';
import RealtimeV15 from './RealtimeV15.jsx';
import ReleaseV16 from './ReleaseV16.jsx';
import AlphaTournamentV20 from './AlphaTournamentV20.jsx';
import ReportsV20 from './ReportsV20.jsx';
import AutonomousTrader from './AutonomousTrader.jsx';
import PaperV20 from './PaperV20.jsx';
import {groups} from './SignalGraphite.jsx';
import AIResearch from './AIResearch.jsx';
import PaperDesk from './PaperDesk.jsx';
import SecurityCenter from './SecurityCenter.jsx';
const tabs=groups.flatMap(g=>g.tabs);
export default function OS({api,auth,dataset,datasets,entry,exit,train,test,setEntry,setExit}){
 const [tab,T]=useState('Autonomous Trader'),[stored,store]=useState(null),[error,E]=useState(''),[busy,B]=useState(false),[name,N]=useState(''),[frame,F]=useState(0),[job,J]=useState(null);
 const scope=tab+'|'+dataset;const scopeRef=useRef(scope);scopeRef.current=scope;
 const data=stored?.scope===scope?stored.value:null;
 function D(value){if(scopeRef.current===scope)store({scope,value})}
 function select(next){if(next!==tab){store(null);J(null);F(0);E('');T(next)}}
 async function perform(fn){B(true);E('');try{await fn()}catch(e){if(scopeRef.current===scope)E(e.message)}finally{if(scopeRef.current===scope)B(false)}}
 const paths={'Strategy Marketplace':'/api/os/library','Experiment Manager':'/api/os/jobs','Portfolio Engine':'/api/os/portfolio-demo','Replay Studio':'/api/os/replay/'+encodeURIComponent(dataset)+'?limit=120','Paper Trading':'/api/os/paper-replay/'+encodeURIComponent(dataset),'Security Center':'/api/os/status'};
 function refresh(){return perform(async()=>{D(paths[tab]?await api(paths[tab]):null);F(0);J(null)})}
 useEffect(()=>{let active=true;D(null);J(null);F(0);E('');if(!paths[tab]){B(false);return;}B(true);api(paths[tab]).then(r=>{if(active)D(r)}).catch(e=>{if(active)E(e.message)}).finally(()=>{if(active)B(false)});return()=>{active=false}},[tab,dataset,auth]);
 function load(s){setEntry(s.entry);setExit(s.exit);E("Règles chargées dans le constructeur.");const h=document.querySelector("#strategy-builder h2");h?.focus();h?.scrollIntoView({block:"start"}); }
 const fmt=x=>typeof x==='number'?x.toFixed(2):'—';
 return <article id="control-center"><div className="line"><div><small className="eyebrow">06 / INSTITUTIONAL OS · PRIVATE RESEARCH</small><h2>Research control center</h2></div><button disabled={busy} onClick={refresh}>Actualiser</button></div>
 <div className="sg-control-layout"><nav className="osnav" aria-label="Modules de recherche">{groups.map(g=><div key={g.name} className="sg-nav-group"><small>{g.name}</small>{g.tabs.map(x=><button key={x} disabled={busy} aria-pressed={x===tab} onClick={()=>select(x)}>{x}</button>)}</div>)}</nav><div className="sg-module-content">{busy&&<p>Chargement…</p>}{error&&<p role="status">{error}</p>}
 {tab==='Data Warehouse'&&<Warehouse api={api} datasets={datasets}/>}
 {tab==='Market Data Center'&&<MarketDataV8 api={api}/>}
 {tab==='Opportunity Radar'&&<OpportunityV9 api={api}/>}
 {tab==='Scalping Terminal'&&<ScalpingV10 api={api}/>}
 {tab==='Day Trading Terminal'&&<DayTradingV11 api={api}/>}
 {tab==='Bot Control Center'&&<BotControlV12 api={api}/>}
 {tab==='Execution Analytics'&&<ExecutionV13 api={api}/>}
 {tab==='AI Research Center'&&<ResearchLabV14 api={api}/>}
 {tab==='Real-Time Paper Trading'&&<RealtimeV15 api={api}/>}
 {tab==='Référence d’exécution V20'&&<PaperV20 api={api}/>}
 {tab==='Release Acceptance'&&<ReleaseV16 api={api}/>}
 {tab==='Alpha Tournament'&&<AlphaTournamentV20 api={api}/>}
 {tab==='Rapports'&&<ReportsV20 api={api}/>}
 {tab==='Autonomous Trader'&&<AutonomousTrader api={api} auth={auth}/>}
 {tab==='Strategy Marketplace'&&<><div className="line"><input placeholder="Nom de stratégie" aria-label="Nom de stratégie" value={name} onChange={e=>N(e.target.value)}/><button disabled={busy||!name.trim()} onClick={()=>perform(async()=>{await api('/api/os/library',auth,{name,dataset,entry,exit});D(await api('/api/os/library'));N('')})}>Enregistrer les blocs actuels</button></div>{Array.isArray(data?.saved)&&Array.isArray(data?.factory)&&<div className="grid"><section><h3>Bibliothèque privée</h3>{data.saved.map(s=><p key={s.id}>{s.name} <button onClick={()=>load(s.definition)}>Charger</button></p>)}</section><section><h3>Factory · 24 hypothèses</h3>{data.factory.map(s=><p key={s.id}>{s.id} <button onClick={()=>load(s)}>Charger</button></p>)}</section></div>}</>}
 {tab==='Experiment Manager'&&<><p>Soumettre les blocs actuels à une validation walk-forward. Le worker doit être lancé par l'opérateur. Fenêtres : {train} / {test} bougies.</p><button disabled={busy||!dataset} onClick={()=>perform(async()=>{await api('/api/os/jobs',auth,{id:crypto.randomUUID(),dataset,entry,exit,train,test});D(await api('/api/os/jobs'))})}>Mettre en file</button>{Array.isArray(data)&&<div className="scroll"><table><thead><tr><th>Job</th><th>Dataset</th><th>État</th><th>Actions</th></tr></thead><tbody>{data.map(x=><tr key={x.id}><td>{x.id.slice(0,8)}</td><td>{x.dataset}</td><td>{x.status}</td><td><button disabled={busy} onClick={()=>perform(async()=>J(await api('/api/os/jobs/'+x.id)))}>Détails</button>{x.status==='queued'&&<button disabled={busy} onClick={()=>perform(async()=>{await api('/api/os/jobs/'+x.id+'/cancel',auth,{});D(await api('/api/os/jobs'))})}>Annuler</button>}</td></tr>)}</tbody></table></div>}{job&&<p>État : {job.status} · Fenêtres évaluées : {job.result?.result?.evaluated_folds??'—'} · Rendement moyen : {fmt(job.result?.result?.mean_test_return_pct)} % {job.error}</p>}</>}
 {tab==='AI Supervisor'&&<AIResearch key={dataset} api={api} dataset={dataset}/>}
 {tab==='Portfolio Engine'&&data?.portfolio&&<><p>{data.source}</p><div className="cards"><section>Capital final <strong>{fmt(data.portfolio.equity)}</strong></section><section>Drawdown <strong>{fmt(data.portfolio.max_drawdown_pct)} %</strong></section><section>Frais <strong>{fmt(data.portfolio.fees)}</strong></section><section>Stress −20 % <strong>{fmt(data.stress?.change_pct)} %</strong></section></div><p>{data.portfolio.note}</p></>}
 {tab==='Paper Trading'&&<PaperDesk api={api}/>}
 {(tab==='Replay Studio'||tab==='Paper Trading')&&data?.frames&&<><p>{tab==='Paper Trading'?'Simulation historique séquentielle, aucun flux temps réel connecté.':'Relecture des bougies clôturées; le lot est déjà chargé dans le navigateur.'}</p><label>Étape {frame+1} / {data.frames.length}<input type="range" min="0" max={Math.max(0,data.frames.length-1)} value={frame} onChange={e=>F(+e.target.value)}/></label><div className="cards">{Object.entries(data.frames[frame]?.bar||data.frames[frame]||{}).filter(([k])=>k!=='ts').map(([k,v])=><section key={k}>{k}<strong> {typeof v==='number'?fmt(v):String(v)}</strong></section>)}</div></>}
 {tab==='Security Center'&&<SecurityCenter api={api}/>}
 </div></div></article>
}