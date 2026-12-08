import React,{useEffect,useState} from 'react';
const names={market_reference:'Marché / référence',limit_reference:'Limite passive / référence',market_stress:'Marché / stress'};
const labels={scalp_v9:'Scalping',trend_continuation:'Tendance',range_reversion:'Consolidation',reversal_research:'Retournement'};
const fmt=x=>x==null?'—':Number.isFinite(Number(x))?Number(x).toLocaleString('fr-FR',{maximumFractionDigits:4}):'—';
const ts=x=>{try{return new Date(Number(BigInt(x)/1000000n)).toISOString().slice(11,23)+' UTC'}catch{return '—'}};
export default function ExecutionV13({api}){
 const [report,R]=useState(null),[error,E]=useState(''),[busy,B]=useState(false),[profile,P]=useState('market_reference'),[filter,F]=useState('all');
 async function reload(){B(true);E('');try{R((await api('/api/execution-v13/status')).report)}catch(e){R(null);E(e.message)}finally{B(false)}}
 useEffect(()=>{reload()},[]);
 const p=report?.profiles?.find(x=>x.profile===profile);
 const rows=(filter==='all'?report?.recent:report?.recent_by_profile?.[filter])||[];
 return <section className="execution-v13"><div className="line"><div><small className="eyebrow">EXECUTION INTELLIGENCE / V13</small><h3>Execution Analytics</h3></div><span className="mode">REPLAY HORS LIGNE</span></div>
 <p className="os-note">Signaux calculés par V9/V11, portefeuille commun par profil. Simulation indépendante du terminal V12 persistant. Aucune exécution réelle ni certitude de remplissage.</p>
 <button disabled={busy} onClick={reload}>Actualiser les analyses</button>{error&&<p role="status">{error}</p>}
 {!report?<p className="empty-state">{busy?'Chargement…':'Aucun rapport V13 publié. Lancez une expérience locale.'}</p>:<>
 <p className="v13-source">{report.source==='synthetic_fixture'?'Données synthétiques — aucune cotation réelle':'Archives historiques — droits déclarés'} · {report.id.slice(0,12)}</p>
 <div className="result-metrics">{[['Signaux calculés',report.computed_signals],['Profils',report.profiles.length],['Événements journalisés',report.observations],['Capital initial / profil',10000]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <h3>Comparaison des modèles d’exécution</h3><div className="scroll"><table><thead><tr><th>Profil</th><th>Capital marqué</th><th>Rendement %</th><th>Drawdown %</th><th>Frais</th><th>Achats simulés</th><th>Expirations</th><th>Annulations</th><th>Délai entrée moyen (ms)</th></tr></thead><tbody>{report.profiles.map(x=><tr key={x.profile}><td>{names[x.profile]}</td><td>{fmt(x.equity)}</td><td className={x.return_pct<0?'negative':x.return_pct>0?'positive':''}>{fmt(x.return_pct)}</td><td>{fmt(x.max_drawdown_pct)}</td><td>{fmt(x.fees)}</td><td>{x.counts.buy_fill||0}</td><td>{x.counts.expired||0}</td><td>{x.counts.cancelled||0}</td><td>{fmt(x.mean_entry_delay_ms)}</td></tr>)}</tbody></table></div>
 <div className="line"><h3>Portefeuille partagé et bots</h3><select aria-label="Profil V13" value={profile} onChange={e=>P(e.target.value)}>{Object.entries(names).map(([k,n])=><option key={k} value={k}>{n}</option>)}</select></div>
 {p&&<><div className="result-metrics">{[['Liquidités',p.cash],['Réservations',p.reserved],['Exposition restante',p.marked_exposure],['Demandes refusées',p.counts.refused||0],['Progression file',p.counts.queue_progress||0],['Remplissages partiels',p.counts.partial_fill||0]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <p>{p.halted?'Arrêt global : '+p.halt_reason:'Aucun arrêt global'} · Les positions restantes sont valorisées, pas liquidées fictivement.</p><div className="scroll"><table><thead><tr><th>Marché</th><th>Bot</th><th>Signaux</th><th>Entrées</th><th>Clôtures</th><th>Refus</th><th>P&L réalisé</th><th>P&L latent</th><th>Non résolu</th></tr></thead><tbody>{p.bots.map(b=><tr key={b.id}><td>{b.symbol}</td><td>{labels[b.strategy]}</td><td>{b.signals}</td><td>{b.entries}</td><td>{b.closed}</td><td>{b.refusals}</td><td>{fmt(b.realized)}</td><td>{fmt(b.latent)}</td><td>{b.unresolved?'Oui':'Non'}</td></tr>)}</tbody></table></div></>}
 <div className="line"><h3>Journal des événements · extrait</h3><select aria-label="Filtre V13" value={filter} onChange={e=>F(e.target.value)}><option value="all">Tous les profils</option>{Object.entries(names).map(([k,n])=><option key={k} value={k}>{n}</option>)}</select></div>
 <div className="scroll"><table><thead><tr><th>Observation</th><th>Profil</th><th>Bot</th><th>Événement</th><th>Motif</th><th>Quantité / montant</th></tr></thead><tbody>{rows.map((x,i)=><tr key={i}><td>{ts(x.observed_ns)}</td><td>{names[x.profile]}</td><td>{x.bot_id||'Global'}</td><td>{x.kind}</td><td>{x.reason||'—'}</td><td>{fmt(x.qty??x.amount)}</td></tr>)}</tbody></table></div>{!rows.length&&<p>Aucun événement dans cet extrait.</p>}
 <p>{report.note}</p></>}
 </section>
}
