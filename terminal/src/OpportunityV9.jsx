import React,{useEffect,useState} from 'react';
const labels={crash:'Chute',rebound_observed:'Rebond observé',volume_anomaly:'Volume atypique',positive_acceleration:'Accélération positive',bid_imbalance:'Déséquilibre acheteur',ask_imbalance:'Déséquilibre vendeur',rebound_candidate:'Candidat rebond',momentum_candidate:'Candidat momentum'};
const reasons={insufficient_contiguous_history:'Historique insuffisant',book_unavailable:'Carnet indisponible',stale_book:'Carnet périmé',wide_spread:'Spread trop large',fall_without_recovery:'Chute sans reprise',no_candidate_pattern:'Aucun motif admissible',volume_not_confirmed:'Volume non confirmé',book_not_supportive:'Carnet non favorable',capture_gap:'Interruption',capture_closed:'Capture clôturée',invalid_book_checksum_or_snapshot:'CRC/carnet invalide',stale_or_skewed_event:'Horodatage invalide',duplicate_or_reordered_trade:'Transaction dupliquée ou désordonnée',trade_silence_reset:'Interruption des transactions',incomplete_capture:'Capture incomplète',outside_observed_window:'Hors fenêtre commune',stale_observation:'Observation ancienne',latest_observation_refused:'Dernière observation refusée'};
const fmt=x=>typeof x==='number'?x.toLocaleString('fr-FR',{maximumFractionDigits:2}):'—';
const ts=x=>{try{return new Date(Number(BigInt(x)/1000000n)).toISOString().slice(11,23)+' UTC'}catch{return '—'}};
const label=(v,d)=>d[v]||v;
export default function OpportunityV9({api}){
 const [report,R]=useState(null),[error,E]=useState(''),[busy,B]=useState(false),[filter,F]=useState('all'),[symbol,S]=useState('all');
 async function reload(){B(true);E('');try{R((await api('/api/opportunity-v9/status')).report)}catch(e){R(null);E(e.message)}finally{B(false)}}
 useEffect(()=>{reload()},[]);
 const subset=filter==='candidate'?report?.recent_candidates:filter==='refused'?report?.recent_refused:report?.recent;
 const recent=(subset||[]).filter(x=>(filter==='all'||x.status===filter)&&(symbol==='all'||x.symbol===symbol)).slice().reverse();
 const show=x=><tr key={x.session+'-'+x.seq+'-'+x.reasons.join()}><td>{ts(x.observed_ns)}</td><td>{x.symbol}</td><td className={x.status==='candidate'?'positive':'muted'}>{x.status==='candidate'?'Candidat':'Refusé'}</td><td>{(x.flags||[]).map(v=>label(v,labels)).join(' · ')||'—'}</td><td>{fmt(x.score)}</td><td>{(x.reasons||[]).map(v=>label(v,reasons)).join(' · ')||'—'}</td></tr>;
 return <section className="opportunity-v9"><div className="line"><div><small className="eyebrow">MARKET INTELLIGENCE / V9</small><h3>Opportunity Radar</h3></div><span className="mode">RECHERCHE HORS LIGNE</span></div>
 <p className="os-note">Signaux historiques expérimentaux. Aucun ordre possible, aucun flux réel connecté. Le score n’est ni une probabilité ni un rendement attendu.</p>
 <button disabled={busy} onClick={reload}>Actualiser le radar</button>{error&&<p role="status">{error}</p>}
 {!report?<p className="empty-state">{busy?'Chargement…':'Aucun rapport publié. Lancez une analyse locale V9.'}</p>:<>
 <p className="v9-source">{report.source==='synthetic_fixture'?'Données synthétiques — aucune cotation réelle':'Archives Kraken — recherche historique'} · {report.id.slice(0,12)}</p>
 <div className="result-metrics">{[['Marchés',report.markets.length],['Observations',report.observations],['Candidats',report.candidate_observations],['Refus',report.refused_observations]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <div className="grid"><section><h3>Classement historique synchronisé</h3><p>Dernières décisions échantillonnées avant {ts(report.ranking.as_of_ns)} ; non exécutables.</p>{!report.ranking.ranked.length?<p>Aucun candidat admissible à cet instant.</p>:<div className="scroll"><table><thead><tr><th>Marché</th><th>Score /100</th><th>Rebond %</th><th>Volume ×</th><th>Spread pb</th></tr></thead><tbody>{report.ranking.ranked.map(x=><tr key={x.symbol}><td>{x.symbol}</td><td>{fmt(x.score)}</td><td>{fmt(x.metrics.rebound_pct)}</td><td>{fmt(x.metrics.volume_ratio)}</td><td>{fmt(x.metrics.spread_bps)}</td></tr>)}</tbody></table></div>}
 {(report.ranking.excluded||[]).map(x=><p key={x.symbol}>{x.symbol} : {label(x.reason,reasons)}</p>)}</section>
 <section><h3>Qualité et anomalies par marché</h3><div className="scroll"><table><thead><tr><th>Marché</th><th>Chutes</th><th>Volumes</th><th>Candidats</th><th>Archive</th></tr></thead><tbody>{report.markets.map(x=><tr key={x.symbol}><td>{x.symbol}</td><td>{x.flags.crash||0}</td><td>{x.flags.volume_anomaly||0}</td><td>{x.candidates_observed}</td><td>{x.complete?'Clôturée':'Incomplète'}</td></tr>)}</tbody></table></div></section></div>
 <div className="line"><h3>Journal des décisions · 20 dernières par état</h3><label>État <select aria-label="Filtre décisions V9" value={filter} onChange={e=>F(e.target.value)}><option value="all">Tous</option><option value="candidate">Candidats</option><option value="refused">Refusés</option></select></label><label>Marché <select aria-label="Filtre marché V9" value={symbol} onChange={e=>S(e.target.value)}><option value="all">Tous</option>{report.markets.map(x=><option key={x.symbol}>{x.symbol}</option>)}</select></label></div>
 <div className="scroll"><table><thead><tr><th>Observation</th><th>Marché</th><th>Décision</th><th>Détections</th><th>Score</th><th>Motifs</th></tr></thead><tbody>{recent.map(show)}</tbody></table></div>
 {!recent.length&&<p>Aucune observation dans cet extrait.</p>}
 <p>Les journaux complets sont conservés dans le stockage local avec empreintes SHA-256. Les interruptions et les refus ne sont pas effacés.</p></>}
 </section>
}
