import React,{useEffect,useRef,useState} from 'react';
const statusNames={running:'Simulation en cours',completed:'Replay terminé · service en veille',stopped:'Service arrêté',fault:'Défaut verrouillé'};
const heart={fresh:'Rapport récent',stale:'Rapport périmé',not_started:'Service non démarré',invalid:'Rapport invalide'};
const euros=x=>x==null||!Number.isFinite(Number(x))?'—':Number(x).toLocaleString('fr-FR',{style:'currency',currency:'EUR'});
const fmt=x=>x==null||!Number.isFinite(Number(x))?'—':Number(x).toLocaleString('fr-FR',{maximumFractionDigits:8});
const date=x=>x==null?'—':new Date(x*1000).toISOString().slice(0,19).replace('T',' ')+' UTC';
export default function PaperV20({api}){
 const [data,S]=useState(null),[error,E]=useState(''),[busy,B]=useState(false),[poll,P]=useState(true);
 const ref=useRef(api);ref.current=api;const refreshRef=useRef(()=>{});
 useEffect(()=>{let mounted=true,active=false;
  async function refresh(){if(active)return;active=true;B(true);try{const r=await ref.current('/api/paper-v20/status');if(mounted){S(r);E('')}}catch(e){if(mounted){S(null);E(e.message)}}finally{active=false;if(mounted)B(false)}}
  refreshRef.current=refresh;refresh();const id=poll?setInterval(refresh,3000):null;
  return()=>{mounted=false;refreshRef.current=()=>{};if(id)clearInterval(id)}
 },[poll]);
 const snap=data?.snapshot,r=snap?.report;
 const stale=r?.marks_stale||!poll||snap?.status==='stopped';
 return <section className="paper-v20" aria-label="Cockpit V20">
  <div className="line"><div><small className="eyebrow">AUTONOMOUS PAPER / V20</small><h3>Autonomous Trader V20</h3></div><span className="mode">SIMULATION UNIQUEMENT</span></div>
  <p className="os-note">Lecture seule du moteur persistant. Aucune cotation réelle, aucun ordre réel. Le scénario de simulation fini ne démontre ni rentabilité ni fonctionnement de marché 24h/24.</p>
  <div className="line"><strong role="status">{heart[data?.heartbeat]||'Observation indisponible'}</strong><span>Âge : {fmt(data?.age_seconds)} s</span><button disabled={busy} onClick={()=>refreshRef.current()}>Actualiser V20</button><button onClick={()=>P(v=>!v)}>{poll?'Suspendre actualisation':'Reprendre actualisation'}</button></div>
  {error&&<p role="alert">{error}</p>}
  {!r?<p className="empty-state">Aucun rapport utilisable. Démarrer le service synthétique séparé depuis le terminal opérateur.</p>:<>
   <p>{statusNames[snap.status]} · Données synthétiques · Observation virtuelle : {date(r.observation_clock_s)}</p>
   <progress aria-label="Progression V20" value={r.observations} max={300}/>
   <p>{r.observations} / 300 observations · {r.orders} ordres fictifs · {r.bot_ranking_descriptive.length} bots configurés</p>
   {stale&&<p role="alert">Valeurs historiques ou non actualisées : ne pas les interpréter comme des cours ou un solde actuel.</p>}
   {r.fault&&<p role="alert">Défaut : {r.fault} · exposition conservée au dernier prix observé.</p>}
   <div className="result-metrics">{[['Capital initial',r.initial_eur],['Capital marqué',r.equity_eur],['P&L net fictif',r.net_pnl_eur],['Liquidités',r.cash_eur],['P&L réalisé',r.realized_eur],['P&L latent',r.unrealized_eur],['Frais fictifs',r.fees_eur],['Capital réel',0]].map(([k,v])=><div key={k}><small>{k}</small><strong>{euros(v)}</strong></div>)}</div>
   <p>Risque : {r.halted?'Arrêt — '+(r.halt_reason||'motif inconnu'):'Pas d’arrêt enregistré'} · Drawdown max. {fmt(Number(r.max_drawdown_fraction)*100)} % · {Object.keys(r.pending).length} intentions en attente.</p>
   <h3>Classement des bots · P&L descriptif</h3>
   <div className="scroll"><table><thead><tr><th>Bot</th><th>Règle</th><th>État</th><th>P&L net</th><th>Frais</th><th>Ordres</th></tr></thead><tbody>{r.bot_ranking_descriptive.map(b=><tr key={b.bot}><td>{b.bot}</td><td>{b.policy}</td><td>{b.quarantined?'Quarantaine':'Configuré'}</td><td>{euros(b.net_pnl_eur)}</td><td>{euros(b.fees)}</td><td>{b.orders}</td></tr>)}</tbody></table></div>
   <h3>Positions fictives ouvertes</h3>{!Object.keys(r.positions).length?<p>Aucune position ouverte.</p>:<div className="scroll"><table><thead><tr><th>Bot</th><th>Actif</th><th>Quantité</th><th>Coût d’entrée</th></tr></thead><tbody>{Object.entries(r.positions).map(([k,p])=><tr key={k}><td>{p.bot}</td><td>{p.symbol}/EUR</td><td>{fmt(p.qty)}</td><td>{euros(p.cost_basis)}</td></tr>)}</tbody></table></div>}
   <h3>Bilans par jour virtuel</h3><p>Couverture partielle des observations, pas un rapport de marché sur 24 heures.</p>
   <div className="scroll"><table><thead><tr><th>Jour UTC</th><th>P&L</th><th>Frais</th></tr></thead><tbody>{r.daily_marks.map(d=><tr key={d.day}><td>{d.day}</td><td>{euros(d.pnl_eur)}</td><td>{euros(d.fees_eur)}</td></tr>)}</tbody></table></div>
   <h3>Journal des décisions et des exécutions</h3>
   <div className="scroll"><table><thead><tr><th>Observation</th><th>Bot</th><th>Actif</th><th>Événement</th><th>Décision</th><th>Motif</th></tr></thead><tbody>{r.recent.map(x=><tr key={x.id}><td>{date(x.observed_s)}</td><td>{x.bot||'Global'}</td><td>{x.symbol||'—'}</td><td>{x.kind}</td><td>{x.side||x.intent||'—'}</td><td>{x.reason||'—'}</td></tr>)}</tbody></table></div>
   <p className="os-note">Journal SHA-256 : {r.journal_head.slice(0,16)}… · Le contrôle du moteur reste local, jamais accessible par cette API.</p>
  </>}
 </section>
}
