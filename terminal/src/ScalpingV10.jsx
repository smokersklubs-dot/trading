import React,{useEffect,useState} from 'react';
const names={latency_low:'Latence basse',reference:'Référence',stress:'Stress coûts / liquidité'};
const states={closed:'Clôturée',refused:'Refusée',open_unresolved:'Non résolue'};
const reasons={no_later_book_observation:'Pas de carnet ultérieur',execution_window_expired:'Fenêtre expirée',missing_venue_timestamp:'Horodatage fournisseur absent',stale_or_skewed_book:'Carnet périmé ou désynchronisé',entry_spread_too_wide:'Spread d’entrée trop large',no_displayed_entry_liquidity:'Liquidité insuffisante',partial_or_zero_exit_liquidity:'Sortie partielle ou impossible',exit_unavailable:'Sortie indisponible'};
const fmt=x=>x==null?'—':Number.isFinite(Number(x))?Number(x).toLocaleString('fr-FR',{maximumFractionDigits:4}):'—';
const ts=x=>{try{return new Date(Number(BigInt(x)/1000000n)).toISOString().slice(11,23)+' UTC'}catch{return '—'}};
export default function ScalpingV10({api}){
 const [report,R]=useState(null),[error,E]=useState(''),[busy,B]=useState(false),[profile,P]=useState('all'),[state,S]=useState('all');
 async function reload(){B(true);E('');try{R((await api('/api/scalping-v10/status')).report)}catch(e){R(null);E(e.message)}finally{B(false)}}
 useEffect(()=>{reload()},[]);
 const recent=(report?.recent||[]).filter(x=>(profile==='all'||x.profile===profile)&&(state==='all'||x.status===state));
 return <section className="scalping-v10"><div className="line"><div><small className="eyebrow">EXECUTION RESEARCH / V10</small><h3>Scalping Terminal</h3></div><span className="mode">SIMULATION HORS LIGNE</span></div>
 <p className="os-note">Aucune exécution réelle. Chaque essai dispose de son propre budget fictif de 100 unités. Les résultats ne constituent pas un portefeuille ni une prévision.</p>
 <button disabled={busy} onClick={reload}>Actualiser les expériences</button>{error&&<p role="status">{error}</p>}
 {!report?<p className="empty-state">{busy?'Chargement…':'Aucun rapport V10 publié. Lancez une expérience locale.'}</p>:<>
 <p className="v10-source">{report.source==='synthetic_fixture'?'Données synthétiques — aucune cotation réelle':'Archives autorisées — recherche historique'} · {report.id.slice(0,12)}</p>
 <div className="result-metrics">{[['Marchés',report.markets.length],['Candidats testés',report.tested_candidates],['Essais indépendants',report.observations],['Candidats omis',report.omitted_candidates]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <h3>Sensibilité à la latence et aux coûts</h3><div className="grid v10-profiles">{report.profiles.map(x=><section className="v10-profile" key={x.profile}><small className="eyebrow">{names[x.profile]||x.profile}</small><h3>{fmt(x.mean_closed_return_pct)} {x.mean_closed_return_pct==null?'':'%'}</h3><small>Moyenne des essais clôturés uniquement</small><p>Clôturés : {x.closed}/{x.trials} · Refus : {x.refused} · Non résolus : {x.unresolved}</p><p>Entrées partielles : {x.partial_entry} · Pertes : {x.negative_closed}</p></section>)}</div>
 <h3>Journal des simulations · 20 dernières</h3><p>Le spread est compris dans les prix du carnet ; frais et slippage sont comptés séparément. Aucune sortie inventée.</p>
 <div className="line"><label>Profil <select aria-label="Profil V10" value={profile} onChange={e=>P(e.target.value)}><option value="all">Tous</option>{Object.entries(names).map(([k,n])=><option key={k} value={k}>{n}</option>)}</select></label><label>État <select aria-label="État V10" value={state} onChange={e=>S(e.target.value)}><option value="all">Tous</option>{Object.entries(states).map(([k,n])=><option key={k} value={k}>{n}</option>)}</select></label></div>
 <div className="scroll"><table><thead><tr><th>Observation</th><th>Marché</th><th>Profil</th><th>État</th><th>Délai réel du replay (ms)</th><th>Flux agressif ±</th><th>Imbalance L2</th><th>Net /100</th><th>Motif</th></tr></thead><tbody>{recent.map(x=><tr key={x.session+'-'+x.candidate_seq+'-'+x.profile}><td>{ts(x.signal_ns)}</td><td>{x.symbol}</td><td>{names[x.profile]}</td><td>{states[x.status]}</td><td>{fmt(x.entry_delay_ms)}</td><td>{fmt(x.microstructure.signed_trade_imbalance_5s)}</td><td>{fmt(x.microstructure.depth_imbalance)}</td><td className={x.net_return_pct<0?'negative':x.net_return_pct>0?'positive':''}>{fmt(x.net_return_pct)}{x.net_return_pct!=null?' %':''}</td><td>{x.reason?reasons[x.reason]||x.reason:'—'}</td></tr>)}</tbody></table></div>
 {!recent.length&&<p>Aucun essai dans cet extrait.</p>}
 <h3>Décomposition des coûts · dernier essai clôturé</h3>{(()=>{const x=[...recent].reverse().find(x=>x.status==='closed');return x?<div className="result-metrics">{[['Mouvement du mid',x.gross_mid_move],['Spread / profondeur',x.spread_depth_cost],['Slippage',x.slippage_cost],['Frais',x.total_fees],['Résultat net',x.net_pnl]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>:<p>Aucune clôture dans cet extrait.</p>})()}
 <p>HftBacktest : adaptateur expérimental séparé. Aucun modèle de file passive certifié, aucune preuve d’exécution réelle.</p><p>{report.note}</p></>}
 </section>
}
