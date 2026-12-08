import React,{useEffect,useMemo,useState} from 'react';
import './quant-motion.css';
import {useProgress,num,fr,pct,dateUtc,linePath,niceRange} from './quantMotion.js';

const gateLabel={rejected:'Rejetée',independent_review_required:'Revue indépendante requise'};
const reasonLabel={insufficient_adjusted_evidence:'preuve statistique insuffisante',insufficient_orders:'trop peu d’ordres (moins de 20)',risk:'risque : arrêt ou drawdown ≥ 10 %',net_or_benchmark:'pas de gain net ou pas mieux que le buy & hold'};
const PAGE=24;
const cost=c=>Array.isArray(c)&&c.length===2?`frais ${c[0]} pb + glissement ${c[1]} pb par côté`:'coûts non disponibles';

function Ring({value,total,t}){
 const share=total?value/total*100*t:0;
 return <svg width="64" height="64" viewBox="0 0 64 64" role="img" aria-label={`${value} sur ${total}`}><circle cx="32" cy="32" r="26" fill="none" stroke="#1A262C" strokeWidth="6"/><circle cx="32" cy="32" r="26" fill="none" stroke="var(--sg-primary)" strokeWidth="6" strokeLinecap="round" pathLength="100" strokeDasharray={`${share.toFixed(2)} 100`} transform="rotate(-90 32 32)"/></svg>;
}

function EquityChart({curve,id}){
 if(!curve)return <p className="qm-empty">Courbe non disponible pour ce fichier de résultat (format antérieur). Les métriques restent valables.</p>;
 const all=[...curve.ensemble,...curve.benchmark];const [lo,hi]=niceRange(all);const W=1000,H=280;
 const eq=linePath(curve.ensemble,lo,hi,W,H),bh=linePath(curve.benchmark,lo,hi,W,H);
 const ticks=[0,1,2,3].map(i=>hi-(hi-lo)*(i+.5)/4);
 const y=v=>H-(v-lo)/(hi-lo)*H;
 return <div className="qm-chart" key={id}>
  <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" style={{height:H}} role="img" aria-label={`Équité de l’ensemble de ${fr(curve.ensemble[0],0)} à ${fr(curve.ensemble.at(-1),0)} euros, buy and hold à ${fr(curve.benchmark.at(-1),0)} euros`}>
   <defs><linearGradient id="qm-eq-grad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#A3E8B5" stopOpacity=".22"/><stop offset="1" stopColor="#A3E8B5" stopOpacity="0"/></linearGradient></defs>
   {ticks.map(v=><line key={v} x1="0" x2={W} y1={y(v)} y2={y(v)} stroke="#16222A" vectorEffect="non-scaling-stroke"/>)}
   <path className="qm-fade" d={eq+` L${W} ${H} L0 ${H} Z`} fill="url(#qm-eq-grad)"/>
   <path className="qm-draw" d={bh} fill="none" stroke="var(--sg-info)" strokeWidth="1.6" vectorEffect="non-scaling-stroke" opacity=".85"/>
   <path className="qm-draw" d={eq} fill="none" stroke="var(--sg-primary)" strokeWidth="2.4" vectorEffect="non-scaling-stroke"/>
  </svg>
  {ticks.map(v=><span key={v} className="qm-axis" style={{top:Math.max(0,Math.min(H-18,y(v)-8))}}>{fr(v,0)} €</span>)}
 </div>;
}

export default function AlphaTournamentV20({api}){
 const [list,setList]=useState(null),[ident,setIdent]=useState(''),[r,setR]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[filter,setFilter]=useState('all'),[all,setAll]=useState(false);
 useEffect(()=>{let on=true;api('/api/tournament-v20/results').then(x=>{if(!on)return;setList(x);setIdent(x.results?.[0]?.id||'')}).catch(e=>on&&setError(e.message));return()=>{on=false}},[]);
 useEffect(()=>{if(!ident)return;let on=true;setBusy(true);setError('');setR(null);setAll(false);
  api('/api/tournament-v20/results/'+encodeURIComponent(ident)).then(x=>on&&setR(x)).catch(e=>on&&setError(e.message)).finally(()=>on&&setBusy(false));return()=>{on=false}},[ident]);
 const t=useProgress(r?.id||'none',1600);
 const rows=useMemo(()=>(r?.development||[]).filter(x=>filter==='all'||(filter==='el'?x.eligible:!x.eligible)),[r,filter]);
 const selectedCount=r?Object.keys(r.selected||{}).length:0;
 const passed=r?(r.forward||[]).filter(f=>f.gate?.status!=='rejected').length:0;
 const ens=r?.ensemble,ensRet=num(ens?.stress?.return_pct),bench=num(r?.benchmark_stress?.return_pct);
 const p=num(ens?.gate?.adjusted_p_approx);
 return <section className="qm" aria-labelledby="qm-at-title">
  <div className="qm-head qm-rise">
   <div>
    <div className="qm-tags"><small className="qm-eyebrow">V20 · TOURNOI HORS LIGNE</small>
     {r&&(r.synthetic?<span className="qm-pill">Synthétique</span>:<span className="qm-pill is-info">Fichier opérateur · non vérifié indépendamment</span>)}
     <span className="qm-pill is-info">Non connecté au runtime</span></div>
    <h3 id="qm-at-title">Alpha Tournament</h3>
    <p>120 variantes en compétition. Sélection sur le développement uniquement, mesure sur le forward, verdict par une porte statistique corrigée. Aucun résultat n’est promu automatiquement.</p>
   </div>
   <div className="qm-controls"><label>Résultat<select value={ident} disabled={!list||busy} onChange={e=>setIdent(e.target.value)}>{(list?.results||[]).map(x=><option key={x.id} value={x.id}>{x.label}{x.synthetic?' · synthétique':''}</option>)}</select></label></div>
  </div>
  {error&&<p role="status" className="qm-warn"><strong>Erreur</strong>{error}</p>}
  {busy&&<p className="qm-empty">Chargement du résultat…</p>}
  {list&&!list.results?.length&&<p className="qm-empty">Aucun résultat disponible.</p>}
  {r&&<>
   <div className="qm-kpis" aria-label="Synthèse">
    <article className="qm-card qm-rise" style={{animationDelay:'.08s'}}><div className="qm-row"><Ring value={r.eligible} total={r.candidates} t={t}/><div className="qm-stack"><small>Éligibles en développement</small><span className="qm-big">{Math.round(r.eligible*t)}<span className="qm-na"> / {r.candidates}</span></span></div></div></article>
    <article className="qm-card qm-rise" style={{animationDelay:'.16s'}}><small>Bots sélectionnés · les autres restent en liquidités</small><span className="qm-big">{Math.round(selectedCount*t)}<span className="qm-na"> / {r.bots_total}</span></span>
     <div className="qm-dots" aria-hidden="true">{Array.from({length:r.bots_total},(_,i)=><span key={i} className={t>(i+1)/(r.bots_total+2)?(i<selectedCount?'on':'lit'):''}/>)}</div></article>
    <article className="qm-card qm-rise" style={{animationDelay:'.24s'}}><small>Ensemble forward · coûts doublés</small>
     {ensRet==null?<span className="qm-na">non disponible (aucune sélection)</span>:<span className={'qm-big '+(ensRet>=0?'pos':'neg')}>{pct(ensRet*t)}</span>}
     <small>Buy &amp; hold : {bench==null?'non disponible':pct(bench)}{num(ens?.stress?.max_drawdown_pct)!=null?` · drawdown ${fr(num(ens.stress.max_drawdown_pct))} %`:''}</small></article>
    <article className={'qm-card qm-rise'+(ens?.gate?.status==='rejected'?' is-bad':'')} style={{animationDelay:'.32s'}}>
     <div className="qm-line"><small>Porte statistique</small><strong style={{color:ens?.gate?.status==='rejected'?'var(--sg-negative)':'var(--sg-warning)'}}>{ens?gateLabel[ens.gate.status]||ens.gate.status:'non évaluée'}</strong></div>
     {p!=null&&<><div className="qm-p" title="Seuil 0,05"><div style={{width:Math.min(100,p*t/0.1*100)+'%'}}/><i style={{left:'50%'}}/></div>
     <small>p ajusté ≈ <strong style={{color:p>.05?'var(--sg-negative)':'var(--sg-positive)'}}>{fr(p*t,3)}</strong> · seuil 0,05 · budget {r.multiplicity_budget} tests</small></>}
    </article>
   </div>

   <div className="qm-panel qm-rise" style={{animationDelay:'.4s'}}>
    <div className="qm-panel-head"><div className="qm-stack"><h4>Équité forward — 10 000 € fictifs</h4><small>Fin de journée, coûts doublés ({cost(r.stress_cost_bps)}) · {dateUtc(r.split)} → {dateUtc(r.end)}</small></div>
     <div className="qm-legend"><span><i style={{background:'var(--sg-primary)'}}/>Ensemble</span><span><i style={{background:'var(--sg-info)'}}/>Buy &amp; hold</span></div></div>
    <EquityChart curve={r.equity_curve_stress} id={r.id}/>
   </div>

   <div className="qm-two">
    <div className="qm-panel qm-rise" style={{animationDelay:'.5s'}}><h4>Entonnoir de sélection</h4>
     {[['Variantes testées',r.candidates,'var(--sg-strong)'],['Éligibles (dév., coûts ×1 et ×2)',r.eligible,'var(--sg-info)'],['Sélectionnées (1 max. par bot)',selectedCount,'var(--sg-primary)'],['Validées par la porte',passed,passed?'var(--sg-warning)':'var(--sg-negative)']].map(([label,n,c])=>
      <div className="qm-stack" key={label}><div className="qm-line"><span>{label}</span><strong className="qm-mono">{Math.round(n*t)}</strong></div><div className="qm-bar"><div style={{background:c,width:(r.candidates?Math.max(n?1.5:0,n/r.candidates*100):0)*Math.min(1,t*1.15)+'%'}}/></div></div>)}
     <small>{passed?'Validée ne veut pas dire promue : une revue indépendante reste obligatoire.':'Aucune variante ne passe la porte : rien n’est promu, le capital fictif reste protégé.'}</small>
    </div>
    <div className="qm-panel qm-rise" style={{animationDelay:'.58s'}}><h4>Bots sélectionnés — forward</h4>
     {!r.forward.length&&<p className="qm-empty">Aucun bot sélectionné : tous restent en liquidités.</p>}
     {r.forward.map(f=>{const s=f.stress,ret=num(s.return_pct),pf=num(s.profit_factor),wr=num(s.win_rate_pct),sh=num(s.sharpe_annualized),fp=num(f.gate?.adjusted_p_approx);return <div className="qm-mini" key={f.id}>
      <div className="qm-span"><span><strong>{f.bot}</strong> <span className="qm-mono" style={{color:'var(--sg-dim)',fontSize:12}}>{f.id}</span></span><span className={'qm-badge '+(f.gate?.status==='rejected'?'bad':'wait')}>{gateLabel[f.gate?.status]||f.gate?.status}{fp!=null?` · p ${fr(fp,3)}`:''}</span></div>
      <div><small>Net stress</small><strong style={{color:ret>=0?'var(--sg-positive)':'var(--sg-negative)'}}>{ret==null?'non défini':pct(ret*t)}</strong></div>
      <div><small>Sharpe</small><strong>{sh==null?'non défini':fr(sh*t)}</strong></div>
      <div><small>Réussite</small><strong>{wr==null?'non défini':fr(wr*t,1)+' %'}</strong></div>
      <div><small>Profit factor</small><strong style={pf==null?{color:'var(--sg-muted)',fontWeight:500,fontSize:13}:null}>{pf==null?'non défini':fr(pf*t)}</strong></div>
     </div>})}
     <small>« non défini » : calcul impossible (par ex. aucune perte). Jamais affiché comme infini ou 0. Classement forward descriptif uniquement.</small>
    </div>
   </div>

   <div className="qm-panel qm-rise" style={{animationDelay:'.66s'}}>
    <div className="qm-panel-head"><h4>Développement — {r.candidates} variantes</h4>
     <div className="qm-seg" role="group" aria-label="Filtre">{[['all','Toutes'],['el','Éligibles'],['no','Non éligibles']].map(([k,l])=><button key={k} type="button" aria-pressed={filter===k} onClick={()=>{setFilter(k);setAll(false)}}>{l}</button>)}</div></div>
    <div className="scroll"><table className="qm-table"><thead><tr><th scope="col">Variante</th><th scope="col">Bot</th><th scope="col">Score</th><th scope="col">Net normal</th><th scope="col">Net stress</th><th scope="col">Ordres stress</th><th scope="col">Statut</th></tr></thead>
     <tbody>{(all?rows:rows.slice(0,PAGE)).map(x=><tr key={x.id}><td className="qm-mono">{x.id}</td><td>{x.bot}</td><td>{num(x.score)==null?'—':fr(num(x.score))}</td><td>{pct(num(x.normal_return_pct))??'—'}</td><td>{pct(num(x.stress_return_pct))??'—'}</td><td>{x.stress_orders}</td><td><span className={'qm-badge '+(x.eligible?'ok':'no')}>{x.eligible?'éligible':'non éligible'}</span></td></tr>)}</tbody></table></div>
    {rows.length>PAGE&&<button type="button" className="qm-ghost" onClick={()=>setAll(!all)}>{all?'Réduire':`Afficher les ${rows.length} lignes`}</button>}
   </div>

   <div className="qm-warn qm-rise" style={{animationDelay:'.74s'}}><strong>Plan {String(r.plan_id).slice(0,12)} · {r.interval_min>=1440?'1 j':r.interval_min+' min'} · normal : {cost(r.cost_bps)} · stress : {cost(r.stress_cost_bps)} · holdout frais vérifié : {r.reserved_fresh_holdout_verified?'oui':'non'}</strong>
    <ul>{(r.limitations||[]).map(l=><li key={l}>{l}</li>)}{(ens?.gate?.reasons||[]).map(x=><li key={x}>Ensemble rejeté : {reasonLabel[x]||x}</li>)}</ul></div>
  </>}
 </section>;
}
