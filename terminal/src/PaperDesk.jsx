import React,{useEffect,useState} from 'react';
const money=v=>Number.isFinite(Number(v))?Number(v).toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2}):'—';
const statuses={running:'Active',paused:'En pause',halted:'Arrêt verrouillé',completed:'Terminée'};
const reasons={drawdown_limit:'Seuil de drawdown atteint',marked_exposure_limit:'Exposition maximale dépassée',stale_quote:'Cotation périmée',operator_kill_switch:'Arrêt d’urgence opérateur',invalid_event:'Donnée invalide',quote_timeout:'Absence de cotation',signal_expired:'Signal expiré',candle_gap_or_duplicate:'Bougie absente ou doublon'};
export default function PaperDesk({api}){
 const [sessions,L]=useState([]),[selected,S]=useState(''),[detail,D]=useState(null),[busy,B]=useState(false),[error,E]=useState(''),[pending,P]=useState(null);
 async function reload(id){const rows=await api('/api/paper/sessions');L(rows);const target=id||rows[0]?.id||'';S(target);D(target?await api('/api/paper/sessions/'+target):null)}
 useEffect(()=>{reload().catch(e=>E(e.message))},[]);
 async function perform(fn){B(true);E('');try{await fn()}catch(e){E(e.message)}finally{B(false)}}
 async function send(req){
   P(req);
   if(req.kind==='create')await api('/api/paper/sessions',undefined,{id:req.id});
   else await api('/api/paper/sessions/'+req.id+'/command',undefined,req.body);
   await reload(req.id);P(null);
 }
 const create=()=>perform(()=>send({kind:'create',id:crypto.randomUUID()}));
 const command=(action,count)=>perform(()=>send({kind:'command',id:selected,body:{request_id:crypto.randomUUID(),expected_revision:detail.revision,action,...(count?{count}:{})}}));
 const s=detail?.state;
 const active=s?.status==='running';
 return <section className="paper-desk">
 <div className="line"><div><small className="eyebrow">PAPER DESK / F07</small><h3>Portefeuille virtuel persistant</h3></div><span className="mode">FLUX RÉEL BLOQUÉ</span></div>
 <p className="os-note">Démonstration synthétique accélérée. Les cotations et exécutions sont fictives. Aucun compte de trading ni ordre réel.</p>
 <div className="line"><button className="primary" disabled={busy||!!pending} onClick={create}>Créer une session démo</button><button disabled={busy} onClick={()=>perform(async()=>{await reload(selected);P(null)})}>Recharger l’état</button>
 <label>Session <select aria-label="Session paper" disabled={busy||!!pending} value={selected} onChange={e=>perform(()=>reload(e.target.value))}><option value="" disabled>Choisir une session</option>{sessions.map(x=><option key={x.id} value={x.id}>{x.id.slice(0,8)} · {statuses[x.status]}</option>)}</select></label></div>
 {error&&<p role="status">{error}</p>}
 {pending&&<p>Requête à confirmer. <button disabled={busy} onClick={()=>perform(()=>send(pending))}>Réessayer la même requête</button> ou rechargez l’état.</p>}
 {s&&<><div className="line"><p>Session : <strong>{statuses[s.status]}</strong> · Révision {detail.revision} · Événements : {s.cursor}/360</p><p>{s.reason?(reasons[s.reason]||s.reason):'Horloge virtuelle'}</p></div>
 <div className="result-metrics">{[['Capital virtuel',money(s.equity)+' $'],['Liquidités',money(s.cash)+' $'],['Position',s.qty+' u.'],['Drawdown max.',money(s.drawdown_pct)+' %'],['P&L réalisé',money(s.realized_pnl)+' $'],['Frais simulés',money(s.fees)+' $'],['Exposition',money(s.exposure_pct)+' %'],['Exécutions',s.fills]].map(([k,v])=><div key={k}><small>{k}</small><strong>{v}</strong></div>)}</div>
 <p>Signal en attente : {s.pending?s.pending.side:'aucun'} · Dernier bid fictif : {s.last_bid??'—'}</p>
 <div className="action-row"><button disabled={busy||!!pending||!active} onClick={()=>command('advance',1)}>1 événement</button><button className="primary" disabled={busy||!!pending||!active} onClick={()=>command('advance',40)}>40 événements</button><button disabled={busy||!!pending||!active} onClick={()=>command('pause')}>Pause</button><button disabled={busy||!!pending||s.status!=='paused'} onClick={()=>command('resume')}>Reprendre</button></div>
 <div className="action-row"><button disabled={busy||!!pending||!active} onClick={()=>{if(window.confirm('Injecter une cotation fictive périmée et verrouiller cette session ?'))command('test_stale')}}>Tester cotation périmée</button><button className="danger-action" disabled={busy||!!pending||!['running','paused'].includes(s.status)} onClick={()=>{if(window.confirm('Arrêt irréversible de cette session de simulation ?'))command('stop')}}>Arrêt d’urgence</button></div>
 <p>Le coupe-circuit annule le signal en attente et interdit toute nouvelle exécution. Il ne liquide pas la position et ne garantit pas une perte maximale.</p>
 <h3>Journal des exécutions simulées</h3>{!detail.fills?.length?<p>Aucune exécution enregistrée.</p>:<div className="scroll"><table><thead><tr><th>Action</th><th>Quantité</th><th>Prix fictif</th><th>Frais</th><th>Horloge virtuelle (ms)</th></tr></thead><tbody>{detail.fills.map((f,i)=><tr key={i}><td>{f.side}</td><td>{f.qty}</td><td>{money(f.price)}</td><td>{money(f.fee)}</td><td>{f.ts}</td></tr>)}</tbody></table></div>}
 <h3>Événements persistants (50 derniers)</h3><div className="scroll"><table><thead><tr><th>Révision</th><th>Type</th><th>État</th><th>Capital</th><th>Motif</th></tr></thead><tbody>{detail.events?.map(e=><tr key={e.revision+'-'+e.ordinal}><td>{e.revision}.{e.ordinal}</td><td>{e.kind}</td><td>{statuses[e.status]}</td><td>{money(e.equity)}</td><td>{e.reason||'—'}</td></tr>)}</tbody></table></div></>}
 </section>
}
