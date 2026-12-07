import React,{useEffect,useState} from 'react';
import './quant-motion.css';
import {useProgress,num,fr,eur,timeUtc,linePath,niceRange} from './quantMotion.js';

const KIND_LABEL={daily:'Quotidien',weekly:'Hebdomadaire',monthly:'Mensuel'};
const STATUS={complete:'complet',partial:'partiel',stale:'périmé',no_data:'aucune donnée'};
const SOURCE={synthetic_fixture:'Synthétique',historical_replay:'Relecture historique',real_time_paper:'Paper temps réel (fictif)'};
const FIELD={services:'État des services',ai_research:'Recherche IA',period_pnl_eur:'P&L de la période',period_fees_eur:'Frais de la période',initial_eur:'Capital initial',current_equity_eur:'Équité',cumulative_pnl_eur:'P&L cumulé',cash_eur:'Liquidités'};
const DAY_RE=/^\d{4}-\d{2}-\d{2}$/;

function download(name,type,text){
 const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

function SeriesChart({series,t,id}){
 if(!series||series.length<2)return <p className="qm-empty">Pas assez d’instantanés observés pour tracer une courbe. Rien n’est interpolé.</p>;
 const W=1000,H=260,eq=series.map(s=>num(s.equity_eur)),fees=series.map(s=>num(s.fees_eur));
 if(eq.some(v=>v==null))return <p className="qm-empty">Série invalide.</p>;
 const t0=series[0].ts,t1=series.at(-1).ts,xs=series.map(s=>t1>t0?(s.ts-t0)/(t1-t0)*W:0);
 const [lo,hi]=niceRange(eq),y=v=>H-(v-lo)/(hi-lo)*H,path=linePath(eq,lo,hi,W,H,xs);
 const maxFee=Math.max(1,...fees.filter(v=>v!=null));
 const down=eq.at(-1)<eq[0],stroke=down?'var(--sg-negative)':'var(--sg-positive)';
 const ticks=[0,1,2,3].map(i=>hi-(hi-lo)*(i+.5)/4);
 return <div className="qm-chart" key={id}>
  <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" style={{height:H}} role="img" aria-label={`Équité de ${fr(eq[0])} à ${fr(eq.at(-1))} euros sur ${series.length} instantanés`}>
   <defs><linearGradient id="qm-rep-grad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={down?'#FF9298':'#75D8AA'} stopOpacity=".18"/><stop offset="1" stopColor={down?'#FF9298':'#75D8AA'} stopOpacity="0"/></linearGradient></defs>
   {ticks.map(v=><line key={v} x1="0" x2={W} y1={y(v)} y2={y(v)} stroke="#16222A" vectorEffect="non-scaling-stroke"/>)}
   {fees.map((f,i)=>f==null||!(f>0)?null:<rect key={i} x={Math.min(W-30,Math.max(0,xs[i]-15))} width="30" y={H-f/maxFee*90*t} height={f/maxFee*90*t} rx="4" fill="var(--sg-warning)" opacity=".7"/>)}
   <path className="qm-fade" d={path+` L${xs.at(-1)} ${H} L0 ${H} Z`} fill="url(#qm-rep-grad)"/>
   <path className="qm-draw" d={path} fill="none" stroke={stroke} strokeWidth="2.4" vectorEffect="non-scaling-stroke"/>
  </svg>
  {ticks.map(v=><span key={v} className="qm-axis" style={{top:Math.max(0,Math.min(H-18,y(v)-8))}}>{fr(v,0)} €</span>)}
  <div className="qm-line" style={{fontSize:11,color:'var(--sg-dim)'}}><span className="qm-mono">{timeUtc(t0)} UTC</span><span className="qm-mono">{timeUtc(t1)} UTC</span></div>
 </div>;
}

export default function ReportsV20({api}){
 const [meta,setMeta]=useState(null),[kind,setKind]=useState('daily'),[day,setDay]=useState(''),[r,setR]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{let on=true;api('/api/reports/meta').then(m=>{if(!on)return;setMeta(m);setDay(m.default_day)}).catch(e=>on&&setError(e.message));return()=>{on=false}},[]);
 useEffect(()=>{if(!DAY_RE.test(day))return;let on=true;setBusy(true);setError('');
  api(`/api/reports/${kind}/${day}`).then(x=>on&&setR(x)).catch(e=>{if(on){setR(null);setError(e.message)}}).finally(()=>on&&setBusy(false));return()=>{on=false}},[kind,day]);
 const t=useProgress(r?kind+day+r.snapshots_in_window:'none',1400);
 const v=k=>num(r?.[k]);
 const kpi=(label,value,cls)=>({label,value,cls});
 const money=(x,c)=>x==null?kpi(null,'non disponible','qm-na'):kpi(null,eur(x*(c?t:1)),'qm-big'+(c&&x<0?' neg':c&&x>0?' pos':''));
 const period=kind==='daily'?'P&L 24 h':'P&L de la période';
 const cards=r?[
  ['Capital initial',money(v('initial_eur'),false)],
  ['Équité actuelle',v('current_equity_eur')==null?money(null):kpi(null,eur(v('initial_eur')+(v('current_equity_eur')-v('initial_eur'))*t),'qm-big')],
  [period,money(v('period_pnl_eur'),true)],
  ['P&L cumulé',money(v('cumulative_pnl_eur'),true)],
  ['Frais fictifs (période)',v('period_fees_eur')==null?money(null):kpi(null,eur(v('period_fees_eur')*t),'qm-big')],
  ['Exécutions simulées',r.orders==null?money(null):kpi(null,String(Math.round(r.orders*t)),'qm-big')]
 ]:[];
 const bots=r?.bot_ranking||[],maxAbs=Math.max(1e-9,...bots.map(b=>Math.abs(num(b.cumulative_pnl_eur)??0)));
 const name=r?`rapport-${r.kind}-${r.day}`:'rapport';
 return <section className="qm" aria-labelledby="qm-rep-title">
  <div className="qm-head qm-rise">
   <div>
    <div className="qm-tags"><small className="qm-eyebrow">PORTEFEUILLE PARTAGÉ · 10 000 € FICTIFS</small>
     {r?.source&&<span className="qm-pill">{SOURCE[r.source]||r.source}</span>}
     {meta&&<span className="qm-pill is-info">{meta.origin==='demo'?'Démonstration':'Registre privé'}</span>}
     {r&&<span className="qm-pill">Statut : {STATUS[r.data_status]||r.data_status}</span>}</div>
    <h3 id="qm-rep-title">Rapports</h3>
    <p>Ce que les bots ont fait du capital fictif. Une donnée absente reste « non disponible », jamais 0 €. Aucun envoi automatique : export local uniquement.</p>
   </div>
   <div className="qm-controls">
    <div className="qm-seg" role="group" aria-label="Période">{(meta?.kinds||['daily','weekly','monthly']).map(k=><button key={k} type="button" aria-pressed={kind===k} onClick={()=>setKind(k)}>{KIND_LABEL[k]||k}</button>)}</div>
    <label>Jour (UTC)<input type="date" value={day} onChange={e=>setDay(e.target.value)} style={{colorScheme:'dark'}}/></label>
   </div>
  </div>
  {error&&<div role="status" className="qm-warn"><strong>Rapport indisponible</strong><p>{error}</p></div>}
  {busy&&!r&&<p className="qm-empty">Chargement du rapport…</p>}
  {r&&<>
   <div className="qm-kpis" aria-label="Indicateurs">{cards.map(([label,c],i)=><article key={label} className={'qm-card qm-rise'+(c.cls.includes('neg')?' is-bad':'')} style={{animationDelay:(.06+i*.06).toFixed(2)+'s'}}><small>{label}</small><span className={c.cls}>{c.value}</span></article>)}</div>

   <div className="qm-panel qm-rise" style={{animationDelay:'.4s'}}>
    <div className="qm-panel-head"><div className="qm-stack"><h4>Équité et frais cumulés</h4><small>{(r.equity_series||[]).length} instantanés observés (référence + fenêtre) · aucun point interpolé</small></div>
     <div className="qm-legend"><span><i style={{background:'var(--sg-negative)'}}/>Équité</span><span><i style={{background:'var(--sg-warning)',height:10,width:10}}/>Frais cumulés</span></div></div>
    <SeriesChart series={r.equity_series} t={t} id={kind+day}/>
   </div>

   <div className="qm-two">
    <div className="qm-panel qm-rise" style={{animationDelay:'.5s'}}><h4>Classement des bots</h4>
     {!bots.length&&<p className="qm-empty">Aucun bot dans ce rapport.</p>}
     {bots.map((b,i)=>{const c=num(b.cumulative_pnl_eur),p=num(b.period_pnl_eur);return <div className="qm-stack" key={b.bot}>
      <div className="qm-line"><span><strong>{i+1}. {b.bot}</strong> <span style={{color:'var(--sg-dim)'}}>{b.status}</span></span><strong className="qm-mono" style={{color:p==null?'var(--sg-dim)':p<0?'var(--sg-negative)':'var(--sg-positive)'}}>{p==null?'période : non disponible':eur(p*t)}</strong></div>
      <div className={'qm-bar'+((c??0)<0?' is-right':'')}><div style={{background:(c??0)<0?'var(--sg-negative)':'var(--sg-positive)',width:(c==null?0:Math.abs(c)/maxAbs*100*t)+'%'}}/></div>
      <small>Cumulé : {c==null?'non disponible':eur(c)}</small></div>})}
     <small>Intentions scriptées du superviseur V12 en démonstration, pas encore reliées aux stratégies V20.</small>
    </div>
    <div className="qm-panel qm-rise" style={{animationDelay:'.58s'}}><h4>Risques</h4>
     <div className="qm-tiles">
      <div className={'qm-tile'+(r.risks?.length?' is-bad':'')}><small>Arrêts / alertes</small><strong className="qm-mono" style={{fontSize:13,color:r.risks?.length?'var(--sg-negative)':'var(--sg-text)'}}>{r.risks?.length?r.risks.join(', '):'aucun'}</strong></div>
      <div className="qm-tile"><small>Opportunités refusées</small><strong>{r.refused_opportunities==null?'non disponible':Math.round(r.refused_opportunities*t)}</strong></div>
      <div className="qm-tile"><small>Positions ouvertes</small><strong>{(r.open_positions||[]).length}</strong></div>
      <div className="qm-tile"><small>Bots désactivés</small><strong style={{fontSize:14}}>{r.disabled_bots?.length?r.disabled_bots.join(', '):'aucun'}</strong></div>
     </div>
     {r.missing?.length>0&&<div className="qm-warn"><strong>Sections manquantes — rapport {STATUS[r.data_status]||r.data_status}</strong><ul>{r.missing.map(m=><li key={m.field}>{FIELD[m.field]||m.field} : {m.reason}</li>)}</ul></div>}
    </div>
   </div>

   <div className="qm-panel qm-actions qm-rise" style={{animationDelay:'.66s'}}>
    <small>Fenêtre {timeUtc(r.window_utc?.[0])} → {timeUtc(r.window_utc?.[1])} UTC · fichiers générés dans le navigateur, jamais versionnés.</small>
    <div className="qm-row"><button type="button" className="qm-primary" onClick={()=>download(name+'.md','text/markdown',r.markdown||'')}>Télécharger Markdown</button>
     <button type="button" className="qm-ghost" onClick={()=>{const {markdown,...rest}=r;download(name+'.json','application/json',JSON.stringify(rest,null,2))}}>Télécharger JSON</button></div>
   </div>
  </>}
 </section>;
}
