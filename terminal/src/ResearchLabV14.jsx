import React,{useEffect,useState} from 'react';
const names={all:'Tous les profils',scalp:'Scalping',intraday:'Intrajournalier',trend_reversal:'Tendance / retournement'};
const reasons={development_ineligible:'Développement non admissible',insufficient_forward_closures:'Clôtures insuffisantes',forward_risk_or_unresolved:'Risque ou position non résolue',nonpositive_forward_return:'Résultat avant non positif',below_fixed_baseline:'Inférieur à la référence',stress_gate_failed:'Stress non validé'};
const fmt=x=>x==null?'—':Number.isFinite(Number(x))?Number(x).toLocaleString('fr-FR',{maximumFractionDigits:4}):'—';
const ts=x=>{try{return new Date(Number(BigInt(x)/1000000n)).toISOString().replace('T',' ').slice(0,19)+' UTC'}catch{return '—'}};
function Policy({p}){return <span>{names[p.group]||p.group} · délai {p.cooldown_s}s · score scalp ≥{p.scalp_min_score} · mouvement 5m ≥{p.day_min_move_bps} pb</span>}
export default function ResearchLabV14({api}){
 const [report,R]=useState(null),[error,E]=useState(''),[busy,B]=useState(false),[fold,F]=useState('fold_2');
 async function reload(){B(true);E('');try{R((await api('/api/research-v14/status')).report)}catch(e){R(null);E(e.message)}finally{B(false)}}
 useEffect(()=>{reload()},[]);
 const f=report?.walk_forward?.find(x=>x.stage===fold);
 return <section className="research-v14"><div className="line"><div><small className="eyebrow">STRATEGY INTELLIGENCE / V14</small><h3>AI Research Center</h3></div><span className="mode">RECHERCHE HORS LIGNE</span></div>
 <p className="os-note">Optuna explore une grille fixe de politiques de filtrage. Capital, frais, règles d'exécution et risque ne sont pas optimisables. Aucun agent autonome ni promotion automatique.</p>
 <button disabled={busy} onClick={reload}>Actualiser la recherche V14</button>{error&&<p role="status">{error}</p>}
 {!report?<p className="empty-state">{busy?'Chargement…':'Aucun rapport V14 publié. Lancez une expérience locale préenregistrée.'}</p>:<>
 <p className="v14-source">Données synthétiques — aucune cotation réelle · Optuna {report.optuna_version} · {report.id.slice(0,12)}</p>
 <div className="result-metrics">{[['Politiques distinctes',report.policy_count],['Essais Optuna',report.optimizer_trials],['Simulations distinctes',report.distinct_simulations],['Réutilisations du cache',report.cache_hits]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div>
 <h3>Chronologie et cloisonnement</h3><div className="v14-windows">{report.config.windows.map((w,i)=><section key={w.name}><small className="eyebrow">{['A / Développement','B / Avant 1 puis développement','C / Avant 2','D / Réservée'][i]}</small><p>{ts(w.start_ns)} → {ts(w.end_ns)}</p><strong>{i===3?'Non évaluée':'Fenêtre chronologique'}</strong></section>)}</div>
 <p>Les données fictives ont déjà servi à V11/V13 : la fenêtre D n'est pas un holdout indépendant inédit. Les portefeuilles sont réinitialisés à chaque fenêtre.</p>
 <h3>Walk-forward · décisions gelées avant chaque fenêtre avant</h3><div className="scroll"><table><thead><tr><th>Pli</th><th>Développement</th><th>Avant</th><th>Score dev.</th><th>Rendement avant %</th><th>Clôtures</th><th>Stress %</th><th>Décision</th></tr></thead><tbody>{report.walk_forward.map(x=><tr key={x.stage}><td>{x.stage}</td><td>{x.development_windows.join(' + ')}</td><td>{x.forward_window}</td><td>{fmt(x.development_score)}</td><td>{fmt(x.forward.return_pct)}</td><td>{x.forward.closed}</td><td>{fmt(x.stress.return_pct)}</td><td className={x.result==='rejected'?'negative':''}>{x.result==='rejected'?'Rejetée':'Recherche seulement'}</td></tr>)}</tbody></table></div>
 <div className="line"><h3>Détail du pli</h3><select aria-label="Pli V14" value={fold} onChange={e=>F(e.target.value)}><option value="fold_1">Pli 1</option><option value="fold_2">Pli 2</option></select></div>
 {f&&<><p><Policy p={f.policy}/></p><div className="result-metrics">{[['Écart dev. / avant',f.generalization_gap],['Référence avant %',f.baseline.return_pct],['Drawdown avant %',f.forward.drawdown_pct],['Positions non résolues',f.forward.unresolved]].map(([k,v])=><div key={k}><small>{k}</small><strong>{fmt(v)}</strong></div>)}</div><p>{f.reasons.length?f.reasons.map(x=>reasons[x]||x).join(' · '):'Gates expérimentaux passés, validation humaine requise.'}</p></>}
 <h3>Strategy Factory · 10 premiers résultats de développement</h3><div className="scroll"><table><thead><tr><th>Politique</th><th>Score dev.</th><th>Admissibilité dev.</th></tr></thead><tbody>{report.development_top.map(x=><tr key={x.policy_id}><td><Policy p={x.policy}/></td><td>{fmt(x.score)}</td><td>{x.development_eligible?'Oui':'Non'}</td></tr>)}</tbody></table></div>
 <h3>Claude Code / Codex</h3><p>Paquets synthétiques de développement et schéma de proposition disponibles par CLI. Agents non exécutés. Toute proposition reste soumise à une revue humaine indépendante.</p><p><strong>{report.final_status==='rejected'?'RECHERCHE REJETÉE':'REVUE HUMAINE REQUISE'}</strong> · Promotion bloquée · Fenêtre réservée non évaluée.</p><p>{report.note}</p></>}
 </section>
}
