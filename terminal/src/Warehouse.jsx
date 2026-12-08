import React,{useEffect,useState} from 'react';
const date=t=>Number.isFinite(t)?new Date(t).toISOString().slice(0,10):'—';
export default function Warehouse({api,datasets}){
 const [rows,R]=useState([]),[ids,I]=useState([]),[report,S]=useState(null),[error,E]=useState(''),[busy,B]=useState(false);
 const reload=()=>api('/api/warehouse/catalog').then(R).catch(e=>E(e.message));
 useEffect(()=>{reload()},[]);
 const toggle=id=>{I(v=>v.includes(id)?v.filter(x=>x!==id):v.length<8?[...v,id]:v);S(null)};
 async function run(){B(true);E('');S(null);try{S(await api('/api/warehouse/compare',undefined,{ids}))}catch(e){E(e.message)}finally{B(false)}}
 const pct=x=>typeof x==='number'?x.toFixed(2)+' %':'—';
 function exportReport(){const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="sklubs-warehouse-report.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 return <section className="warehouse-view"><h3>Data Warehouse · Versions immuables</h3><p>Imports opérateur uniquement. Les données académiques exploratoires ne sont pas automatiquement intégrées au terminal. Sélectionnez 2 à 8 instantanés compatibles.</p>
 <button disabled={busy} onClick={reload}>Actualiser le catalogue</button>
 {error&&<p role="status">{error}</p>}
 {!rows.length?<p className="empty-state">Aucun instantané autorisé importé. Utilisez la CLI warehouse_f05.py.</p>:<div className="scroll"><table><thead><tr><th>Choix</th><th>Actif</th><th>Marché / intervalle</th><th>Source / volume</th><th>Période</th><th>Bougies</th><th>Empreinte</th></tr></thead><tbody>{rows.map(x=><tr key={x.id}><td><input aria-label={'Comparer '+x.asset+' '+x.id.slice(0,8)} type="checkbox" checked={ids.includes(x.id)} disabled={busy} onChange={()=>toggle(x.id)}/></td><td>{x.asset}/{x.quote}</td><td>{x.venue} · {x.interval_ms/60000} min</td><td>{x.source} · {x.volume_unit}</td><td>{date(x.first)} → {date(x.last)}</td><td>{x.count}</td><td><code title={x.sha256}>{x.sha256.slice(0,12)}</code></td></tr>)}</tbody></table></div>}
 <div className="action-row"><button className="primary" disabled={busy||ids.length<2} onClick={run}>{busy?'Calcul en cours…':'Comparer les 20 stratégies'}</button></div>
 {report&&<><p>{report.count_per_dataset} bougies communes · {report.development_count} développement / {report.evaluation_count} évaluation · {date(report.evaluation_first)} début évaluation</p><p className="os-note">{report.warning}</p><button onClick={exportReport}>Exporter le rapport JSON</button><div className="scroll"><table><thead><tr><th>Stratégie</th>{report.datasets.map(d=><th key={d.dataset}>{d.source.asset}/{d.source.quote} · {d.dataset.slice(0,8)}</th>)}</tr></thead><tbody>{report.datasets[0].evaluation.map(s=><tr key={s.id}><td>{s.id}</td>{report.datasets.map(d=>{const x=d.evaluation.find(v=>v.id===s.id);return <td key={d.dataset} className={x.return_pct<0?'negative':x.return_pct>0?'positive':''}>{pct(x.return_pct)} · DD {pct(x.max_drawdown_pct)}{x.halted?' · arrêt risque':''}</td>})}</tr>)}</tbody></table></div></>}
 <small>Sources de démonstration et imports historiques disponibles : {datasets.length}. Aucune connexion au trading réel.</small></section>
}
