import React,{useEffect,useState} from 'react';
const names={scalp_v9:'Scalping V9',trend_continuation:'Continuation de tendance',range_reversion:'Retour en consolidation',reversal_research:'Recherche de retournement'};
const timeframes=[['60','1 min'],['300','5 min'],['900','15 min'],['1800','30 min'],['3600','1 h'],['14400','4 h']];
const regime={uptrend:'Hausse',downtrend:'Baisse',range:'Consolidation',warming_up:'Préchauffage'};
const fmt=x=>x==null?'—':Number.isFinite(Number(x))?Number(x).toLocaleString('fr-FR',{maximumFractionDigits:4}):'—';
const ts=x=>{if(x==null)return '—';try{return new Date(Number(BigInt(x)/1000000n)).toISOString().replace('T',' ').slice(0,19)+' UTC'}catch{return '—'}};
function Curve({points}){
 const vals=(points||[]).map(x=>Number(x.equity));
 if(vals.length<2||!vals.every(Number.isFinite))return <p>Courbe indisponible.</p>;
 const min=Math.min(...vals),max=Math.max(...vals),span=Math.max(1,max-min),t0=Number(BigInt(points[0].ns)/1000000n),t1=Number(BigInt(points.at(-1).ns)/1000000n);
 const path=points.map((p,i)=>(i?'L':'M')+(20+560*(Number(BigInt(p.ns)/1000000n)-t0)/Math.max(1,t1-t0)).toFixed(2)+' '+(130-105*(Number(p.equity)-min)/span).toFixed(2)).join(' ');
 return <svg viewBox="0 0 600 155" role="img" aria-label="Courbe de capital virtuel valorisé au bid" className="day-curve"><path d="M20 25H580 M20 77H580 M20 130H580" stroke="#29363b" fill="none"/><path d={path} fill="none" stroke="#A3E8B5" strokeWidth="2"/><text x="20" y="13" fill="#bac8c5" fontSize="11">{fmt(max)}</text><text x="20" y="149" fill="#bac8c5" fontSize="11">{fmt(min)}</text></svg>
}
export default function DayTradingV11({api}){
 const [report,R]=useState(null),[error,E]=useState(''),[busy,B]=useState(false),[symbol,S]=useState('BTC/USD'),[strategy,T]=useState('trend_continuation');
 async function reload(){B(true);E('');try{R((await api('/api/day-v11/status')).report)}catch(e){R(null);E(e.message)}finally{B(false)}}
 useEffect(()=>{reload()},[]);
 const m=report?.markets?.find(x=>x.symbol===symbol)||report?.markets?.[0],p=m?.portfolios?.find(x=>x.strategy===strategy);
 return <section className="day-v11"><div className="line"><div><small className="eyebrow">INTRADAY RESEARCH / V11</small><h3>Day Trading Terminal</h3></div><span className="mode">SIMULATION HORS LIGNE</span></div>
 <p className="os-note">Aucun ordre réel. Comparaison de portefeuilles virtuels séparés. Les résultats ne sont pas cumulés entre stratégies ou marchés.</p>
 <button disabled={busy} onClick={reload}>Actualiser la recherche</button>{error&&<p role="status">{error}</p>}
 {!report?<p className="empty-state">{busy?'Chargement…':'Aucun rapport V11 publié. Lancez une expérience locale.'}</p>:<>
 <p className="v11-source">{report.source==='synthetic_fixture'?'Données synthétiques — aucune cotation réelle':'Archives autorisées — recherche historique'} · {report.id.slice(0,12)}</p>
 <div className="line"><label>Marché <select aria-label="Marché V11" value={m.symbol} onChange={e=>S(e.target.value)}>{report.markets.map(x=><option key={x.symbol}>{x.symbol}</option>)}</select></label><span>{m.complete?'Archive clôturée':'Archive incomplète'}</span></div>
 <div className="result-metrics">{[['Événements',m.input_events],['Portefeuilles',m.portfolios.length],['Capital initial par stratégie',report.config.initial],['Régime final observé',regime[m.last_context?.regime]||'—']].map(([k,v])=><div key={k}><small>{k}</small><strong>{typeof v==='number'?fmt(v):v}</strong></div>)}</div>
 <h3>Contexte multi-timeframe</h3><div className="scroll"><table><thead><tr><th>Intervalle</th><th>Bougies closes</th><th>Variation du contexte %</th><th>Dernière clôture connue</th></tr></thead><tbody>{timeframes.map(([k,n])=><tr key={k}><td>{n}</td><td>{fmt(m.bars?.[k])}</td><td>{fmt(m.last_context?.context?.returns_pct?.[k])}</td><td>{ts(m.last_context?.context?.context_last_close_ns?.[k])}</td></tr>)}</tbody></table></div>
 <p>Fenêtre commune par marché : {ts(m.evaluation_start_ns)} → {ts(m.evaluation_end_ns)}. Bougies construites en temps d’observation.</p>
 {!m.portfolios.length?<p className="empty-state">Comparaison indisponible : {m.reason||'historique insuffisant'}.</p>:<>
 <h3>Scalping / Day Trading · Comparatif</h3><div className="scroll"><table><thead><tr><th>Stratégie</th><th>Rendement marqué %</th><th>Drawdown %</th><th>Signaux</th><th>Entrées</th><th>Clôtures</th><th>Durée moy. (s)</th><th>Non résolu</th></tr></thead><tbody>{m.portfolios.map(x=><tr key={x.strategy}><td>{names[x.strategy]}</td><td className={x.marked_return_pct<0?'negative':x.marked_return_pct>0?'positive':''}>{fmt(x.marked_return_pct)}</td><td>{fmt(x.max_drawdown_pct)}</td><td>{x.signals}</td><td>{x.entries}</td><td>{x.closed}</td><td>{fmt(x.mean_closed_hold_seconds)}</td><td>{x.unresolved?'Oui':'Non'}</td></tr>)}</tbody></table></div>
 <div className="line"><h3>Portefeuille individuel</h3><select aria-label="Stratégie V11" value={strategy} onChange={e=>T(e.target.value)}>{m.portfolios.map(x=><option key={x.strategy} value={x.strategy}>{names[x.strategy]}</option>)}</select></div>
 {p&&<><div className="result-metrics">{[['Capital marqué',p.equity],['P&L réalisé',p.realized_pnl],['P&L latent',p.unrealized_pnl],['Frais',p.fees],['Position restante',p.position_qty],['Sorties partielles',p.partial_exits]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div><Curve points={p.curve}/><p>{p.halted?'Arrêt : '+p.halt_reason:'Aucun arrêt du portefeuille'} · {p.unresolved?'Position restante non liquidée':'Pas de position restante'}</p></>}</>}
 <h3>Journal des événements · extrait</h3><div className="scroll"><table><thead><tr><th>Observation UTC</th><th>Stratégie</th><th>Événement</th><th>Motif</th></tr></thead><tbody>{report.recent.filter(x=>x.symbol===m.symbol).map((x,i)=><tr key={i}><td>{ts(x.observed_ns)}</td><td>{names[x.strategy]}</td><td>{x.kind}</td><td>{x.reason||'—'}</td></tr>)}</tbody></table></div>
 <p>{report.note}</p></>}
 </section>
}
