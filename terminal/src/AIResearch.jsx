import React,{useState} from 'react';
const roles=[
 ['Market Analyst','Lecture seule','Analyse des régimes et de la provenance'],
 ['Performance Auditor','Lecture seule','Sharpe, Sortino, Profit Factor et références'],
 ['Quant Researcher','Proposition JSON','Hypothèses sur données de développement'],
 ['Strategy Optimizer','Proposition JSON','Validation walk-forward et budget prédéfini'],
 ['Risk Manager','Indépendant de l’IA','Contrôle des limites et arrêts'],
 ['AI Supervisor','Validation humaine','Aucune promotion ou exécution autonome']
];
const number=x=>typeof x==='number'?x.toFixed(2):'—';
export default function AIResearch({api,dataset}){
 const [report,R]=useState(null),[busy,B]=useState(false),[error,E]=useState('');
 async function run(){B(true);E('');R(null);try{R(await api('/api/ai/audit/'+encodeURIComponent(dataset)))}catch(e){E(e.message)}finally{B(false)}}
 function save(){const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='sklubs-f06-audit.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 return <div className="oscontent"><h3>Supervision de la recherche</h3>
 <p className="os-note">Modèle non connecté à cette interface. Claude Code et Codex sont configurés dans le dépôt ; leur lancement externe reste à valider. Ollama est facultatif. Aucun ordre réel.</p>
 <div className="os-status">{roles.map(([name,state,detail])=><div key={name}><small>{name}</small><strong>{state}</strong><small>{detail}</small></div>)}</div>
 <h3>Audit quantitatif déterministe</h3><p>Calcul Python sur les 360 dernières bougies au maximum du jeu sélectionné. Ne transmet aucune donnée à un modèle. Exporter uniquement si les droits de partage sont vérifiés.</p>
 <button className="primary" disabled={busy||!dataset} onClick={run}>{busy?'Calcul en cours…':'Calculer l’audit des 20 stratégies'}</button>
 {error&&<p role="status">{error}</p>}
 {report&&<><p>{report.audit.count} bougies · {report.audit.negative_count} résultats négatifs · {report.audit.halts} arrêts de risque</p>
 <p className="os-note">{report.audit.note}</p>
 <p>Source : {report.source.source}</p><p>Passif 10 % : {number(report.audit.baseline_10pct.buy_hold_return_pct)} % · Passif 100 % : {number(report.audit.baseline_full_exposure.buy_hold_return_pct)} %</p>
 <button onClick={save}>Exporter l’audit JSON</button>
 <div className="scroll"><table><thead><tr><th>Stratégie</th><th>Rendement %</th><th>Drawdown %</th><th>Sharpe/barre</th><th>Sortino/barre</th><th>Profit Factor</th><th>Arrêt risque</th></tr></thead><tbody>{report.audit.runs.map(x=><tr key={x.id}><td>{x.id}</td><td className={x.return_pct<0?'negative':x.return_pct>0?'positive':''}>{number(x.return_pct)}</td><td>{number(x.drawdown_pct)}</td><td>{number(x.sharpe_per_bar)}</td><td>{number(x.sortino_per_bar)}</td><td>{number(x.profit_factor)}</td><td>{x.halt_event?x.halt_event.observable_regime:'—'}</td></tr>)}</tbody></table></div></>}
 <h3>Flux d’approbation</h3><p>Proposition JSON → empreintes et validation humaine → simulation de développement → rapport → examen humain. Aucune fusion automatique.</p>
 <code className="os-code">AGENTS.md · .claude/agents/ · .codex/agents/ · research_f06.py</code></div>;
}
