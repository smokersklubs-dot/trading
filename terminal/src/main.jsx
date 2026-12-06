import React,{useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {createChart,CandlestickSeries,LineSeries} from 'lightweight-charts';
import './style.css';
import OS from './OS.jsx';
const initial=(rules)=>({mode:'all',rules});
function Chart({data,equity=false}){
 const ref=useRef(null);
 useEffect(()=>{if(!ref.current||!data?.length)return;
 const chart=createChart(ref.current,{autoSize:true,height:290,layout:{background:{color:'#111c2a'},textColor:'#a5b8cd',attributionLogo:true},grid:{vertLines:{color:'#223247'},horzLines:{color:'#223247'}},timeScale:{timeVisible:true}});
 const series=equity?chart.addSeries(LineSeries,{color:'#5eead4',lineWidth:2}):chart.addSeries(CandlestickSeries,{upColor:'#46cfa4',downColor:'#eb7289',borderVisible:false,wickUpColor:'#46cfa4',wickDownColor:'#eb7289'});
 series.setData(data.map(x=>equity?{time:x.ts/1000,value:x.equity}:{time:x.ts/1000,open:x.open,high:x.high,low:x.low,close:x.close}));
 chart.timeScale().fitContent();return()=>chart.remove();
 },[data,equity]);
 return <div ref={ref} className="chart" aria-label={equity?'Courbe de capital':'Graphique OHLC'}/>;
}
function Block({label,block,setBlock,fields}){
 const update=(i,j,val)=>setBlock({...block,rules:block.rules.map((r,k)=>k===i?r.map((x,l)=>l===j?val:x):r)});
 return <section><div className="line"><h3>{label}</h3><select value={block.mode} onChange={e=>setBlock({...block,mode:e.target.value})}><option value="all">Toutes (AND)</option><option value="any">Au moins une (OR)</option></select></div>
 {block.rules.map((r,i)=><div className="rule" key={i}>
 <select aria-label={label+' indicateur '+i} value={r[0]} onChange={e=>update(i,0,e.target.value)}>{fields.map(f=><option key={f}>{f}</option>)}</select>
 <select aria-label={label+' opérateur '+i} value={r[1]} onChange={e=>update(i,1,e.target.value)}>{['>','<','>=','<='].map(f=><option key={f}>{f}</option>)}</select>
 <select aria-label={label+' type '+i} value={typeof r[2]==='number'?'number':'feature'} onChange={e=>update(i,2,e.target.value==='number'?0:fields[0])}><option value="number">Seuil</option><option value="feature">Indicateur</option></select>
 {typeof r[2]==='number'?<input aria-label={label+' seuil '+i} type="number" step="any" value={r[2]} onChange={e=>update(i,2,Number(e.target.value))}/>:<select value={r[2]} onChange={e=>update(i,2,e.target.value)}>{fields.map(f=><option key={f}>{f}</option>)}</select>}
 <button disabled={block.rules.length===1} onClick={()=>setBlock({...block,rules:block.rules.filter((_,k)=>k!==i)})}>×</button></div>)}
 <button disabled={block.rules.length>=8} onClick={()=>setBlock({...block,rules:[...block.rules,[fields[0],'>',0]]})}>+ Condition</button></section>;
}
function App(){
 const [user,U]=useState('research'),[password,P]=useState(''),[auth,A]=useState(''),[datasets,D]=useState([]),[dataset,S]=useState(''),[market,M]=useState(null),[rank,R]=useState([]),[journal,J]=useState([]),[status,T]=useState('Connexion requise'),[entry,E]=useState(initial([['ZScore','<',-1.5]])),[exit,X]=useState(initial([['ZScore','>',0]])),[period,Q]=useState(14),[train,TR]=useState(180),[test,TE]=useState(90),[result,B]=useState(null),[busy,Y]=useState(false);
 const api=async(path,token=auth,body)=>{const r=await fetch(path,{headers:{Authorization:'Basic '+token,...(body?{'Content-Type':'application/json'}:{})},...(body?{method:'POST',body:JSON.stringify(body)}:{})});if(!r.ok)throw Error('HTTP '+r.status);return r.json()};
 const login=async e=>{e.preventDefault();try{const token=btoa(user+':'+password);const d=await api('/api/datasets',token);A(token);P('');D(d);S(d[0]?.id||'');T('Connecté · simulation')}catch(e){T(e.message)}};
 useEffect(()=>{if(!auth||!dataset)return;let live=true;M(null);R([]);B(null);T('Chargement...');Promise.all([api('/api/market/'+encodeURIComponent(dataset)),api('/api/ranking/'+encodeURIComponent(dataset)),api('/api/journal')]).then(([m,r,j])=>{if(live){M(m);R(r.ranking);J(j);T('Connecté · recherche uniquement')}}).catch(e=>{if(live)T(e.message)});return()=>{live=false}},[auth,dataset]);
 async function run(walk){Y(true);B(null);try{const v=await api('/api/research',auth,{dataset,entry,exit,period,train,test,walk});B(v);J(await api('/api/journal'));T('Expérience enregistrée #'+v.id)}catch(e){T(e.message)}finally{Y(false)}}
 const fields=market?.fields||['close','ZScore','RSI'];const r=result?.result;
 return <><header><div><b>SKLUBS</b><span> / QUANT TERMINAL</span></div><span className="mode">RESEARCH ONLY · F03</span></header><main><div className="line"><div><small>PRIVATE WORKSPACE</small><h1>Professional trading terminal</h1></div><span className="status">{status}</span></div>
 {!auth?<form onSubmit={login} className="panel"><h2>Connexion privée</h2><input aria-label="Utilisateur" value={user} onChange={e=>U(e.target.value)}/><input aria-label="Mot de passe" type="password" value={password} onChange={e=>P(e.target.value)}/><button>Connexion</button></form>:<>
 <div className="line"><label>Dataset <select disabled={busy} value={dataset} onChange={e=>S(e.target.value)}>{datasets.map(d=><option key={d.id}>{d.id}</option>)}</select></label><button disabled={busy} onClick={()=>{A('');M(null);R([]);J([]);B(null);T('Déconnecté')}}>Déconnexion</button></div>
 <div className="cards"><article><small>Dataset</small><strong>{dataset}</strong></article><article><small>Provenance déclarée</small><strong>{market?.source?.source||'—'}</strong></article><article><small>Mode</small><strong>Simulation spot</strong></article><article><small>Ordres réels</small><strong>Indisponibles</strong></article></div>
 <div className="grid"><article><h2>Market chart</h2><small>Dernières 360 bougies · données démo ou import autorisé</small><Chart data={market?.bars}/><small>Graphiques par <a href="https://www.tradingview.com/">TradingView Lightweight Charts™</a></small></article>
 <article><h2>Strategy builder</h2><Block label="Entrée" block={entry} setBlock={E} fields={fields}/><Block label="Sortie" block={exit} setBlock={X} fields={fields}/><div className="rule"><label>Période <input type="number" min="2" max="50" value={period} onChange={e=>Q(+e.target.value)}/></label><label>Train <input type="number" min="60" max="2000" value={train} onChange={e=>TR(+e.target.value)}/></label><label>Test <input type="number" min="30" max="1000" value={test} onChange={e=>TE(+e.target.value)}/></label></div><button disabled={!market||busy} onClick={()=>run(false)}>Backtest</button> <button disabled={!market||busy} onClick={()=>run(true)}>Walk-forward</button></article></div>
 <article><h2>Experiment results</h2>{!r?<p>Aucun résultat sélectionné.</p>:r.folds?<><p>Fenêtres évaluées : {r.evaluated_folds} / {r.folds.length} · rendement moyen par fenêtre : {r.mean_test_return_pct?.toFixed(2)??'—'} %</p><table><thead><tr><th>Fenêtre</th><th>Période</th><th>Rendement test</th></tr></thead><tbody>{r.folds.map((f,i)=><tr key={i}><td>{i+1}</td><td>{f.selected?.period??'—'}</td><td>{f.test?.return_pct?.toFixed(2)??'—'}</td></tr>)}</tbody></table><p>{r.note}</p></>:<><p>Rendement {r.return_pct.toFixed(2)} % · Drawdown {r.max_drawdown_pct.toFixed(2)} % · Frais {r.fees.toFixed(2)} · Ordres {r.orders.length}</p><Chart data={r.curve} equity/></>}</article>
 <div className="grid"><article><h2>Strategy ranking</h2><p>Classement descriptif des dernières 360 bougies, pas une recommandation.</p><div className="scroll"><table><thead><tr><th>Stratégie</th><th>Rendement</th><th>Drawdown</th><th>Sharpe/barre</th><th>Éligible</th></tr></thead><tbody>{rank.map(x=><tr key={x.id}><td>{x.id}</td><td>{x.return_pct.toFixed(2)}%</td><td>{x.max_drawdown_pct.toFixed(2)}%</td><td>{x.sharpe_per_bar?.toFixed(3)??'—'}</td><td>{x.rank_eligible?'Oui':'Non'}</td></tr>)}</tbody></table></div></article>
 <article><h2>Audit journal</h2>{journal.map(x=><p key={x.id}>#{x.id} · {x.kind} · {x.request?.dataset} · {x.created_at}</p>)}<h2>AI Research</h2><p>Ollama local via CLI; aucune décision automatique réelle. Vérification du modèle requise.</p></article></div></>}
 {auth&&<OS api={api} auth={auth} dataset={dataset} datasets={datasets} entry={entry} exit={exit} train={train} test={test} setEntry={E} setExit={X}/>}
 </main></>;
}
createRoot(document.getElementById('root')).render(<App/>);