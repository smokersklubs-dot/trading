import React,{useEffect,useState} from 'react';
const names={scalp_v9:'Scalping',trend_continuation:'Tendance',range_reversion:'Consolidation',reversal_research:'Retournement'};
const statusNames={ready:'Préparation',running:'Replay cadencé',completed:'Replay terminé',fault:'Défaut verrouillé'};
const heart={fresh:'Rapport récent',stale:'Rapport périmé — vérifier le service',not_started:'Service non observé',invalid:'Rapport invalide'};
const tf=[['60','1 min'],['300','5 min'],['900','15 min'],['1800','30 min'],['3600','1 h'],['14400','4 h']];
const fmt=x=>x==null?'—':Number.isFinite(Number(x))?Number(x).toLocaleString('fr-FR',{maximumFractionDigits:4}):'—';
const ts=x=>{if(x==null)return '—';try{return new Date(Number(BigInt(x)/1000000n)).toISOString().replace('T',' ').slice(0,19)+' UTC'}catch{return '—'}};
export default function RealtimeV15({api}){
 const [data,S]=useState(null),[error,E]=useState(''),[busy,B]=useState(false);
 useEffect(()=>{let mounted=true,active=false;async function refresh(){if(active)return;active=true;try{const r=await api('/api/realtime-v15/status');if(mounted){S(r);E('')}}catch(e){if(mounted){E(e.message);S(null)}}finally{active=false}}refresh();const id=setInterval(refresh,2000);return()=>{mounted=false;clearInterval(id)}},[]);
 async function refresh(){B(true);E('');try{S(await api('/api/realtime-v15/status'))}catch(e){E(e.message);S(null)}finally{B(false)}}
 const r=data?.report,c=r?.context;
 return <section className="realtime-v15"><div className="line"><div><small className="eyebrow">PAPER OPERATIONS / V15</small><h3>Real-Time Paper Trading</h3></div><span className="mode">FLUX FICTIF CADENCÉ</span></div>
 <p className="os-note">Simulation persistante sur archive synthétique. Aucun flux marché autorisé connecté, aucune cotation actuelle et aucun ordre réel. Le service tourne séparément du terminal.</p>
 <div className="line"><strong>{heart[data?.heartbeat]||'Observation indisponible'}</strong><span>Âge du rapport : {fmt(data?.age_seconds)} s</span><button disabled={busy} onClick={refresh}>Actualiser V15</button></div>{error&&<p role="status">{error}</p>}
 {!r?<p className="empty-state">Aucun rapport utilisable. Le pilote V15 doit être lancé explicitement par l’opérateur.</p>:<>
 <p className="v15-source">Données synthétiques — aucune cotation réelle · {statusNames[r.status]} · Révision {r.revision}</p>
 <p>Horloge virtuelle : {ts(r.virtual_time_ns)} · {fmt(r.cursor)} / {fmt(r.total)} événements</p><progress aria-label="Progression du replay V15" value={r.cursor} max={r.total}/>
 <div className="result-metrics">{[['Capital marqué',r.equity],['Liquidités',r.cash],['Réservé',r.reserved],['Disponible',r.free_cash],['Exposition',r.marked_exposure],['Drawdown max. %',r.max_drawdown_pct],['Signaux calculés',r.counts?.strategy_signal||0],['Entrées simulées',r.counts?.buy_fill||0]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <h3>Contexte et qualité du flux</h3><div className="line"><strong>{c?.warmup_ready?'Contexte intrajournalier disponible':'Préchauffage — décisions bloquées'}</strong><span>Délai observé p95 : {fmt(c?.observed_delay_p95_ms)} ms (fictif)</span></div>
 <div className="v15-timeframes">{tf.map(([k,n])=><section key={k}><small>{n}</small><h3>{fmt(c?.closed_bars?.[k])}</h3><small>Bougies closes</small></section>)}</div>
 <p>{r.global_halt?'Arrêt global : '+r.global_reason:'Aucun arrêt global enregistré'} · Les positions restantes sont conservées et non liquidées fictivement.</p>
 <h3>Portefeuille partagé · 4 bots</h3><div className="scroll"><table><thead><tr><th>Bot</th><th>Signaux</th><th>Réservé</th><th>Quantité</th><th>Ordre simulé en attente</th><th>P&L réalisé</th><th>Frais</th><th>Non résolu</th></tr></thead><tbody>{r.bots.map(b=><tr key={b.id}><td>{names[b.strategy]||b.strategy}</td><td>{b.signals}</td><td>{fmt(b.reserved)}</td><td>{fmt(b.qty)}</td><td>{b.pending?.side||'—'}</td><td>{fmt(b.realized)}</td><td>{fmt(b.fees)}</td><td>{b.unresolved?'Oui':'Non'}</td></tr>)}</tbody></table></div>
 <h3>Journal persistant · extrait</h3><div className="scroll"><table><thead><tr><th>Observation</th><th>Bot</th><th>Événement</th><th>Motif</th><th>Quantité / montant</th></tr></thead><tbody>{r.recent.map((x,i)=><tr key={i}><td>{ts(x.observed_ns)}</td><td>{x.bot_id||'Global'}</td><td>{x.kind}</td><td>{x.reason||'—'}</td><td>{fmt(x.qty??x.amount)}</td></tr>)}</tbody></table></div>
 <p>Archive SHA-256 : {r.manifest_sha256.slice(0,16)}… · {r.note}</p></>}
 </section>
}
