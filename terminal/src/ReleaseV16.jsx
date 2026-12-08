import React,{useEffect,useState} from 'react';
export default function ReleaseV16({api}){
 const [r,R]=useState(null),[e,E]=useState('');
 useEffect(()=>{let active=true;api('/api/release-v16/status').then(x=>{if(active)R(x)}).catch(x=>{if(active)E(x.message)});return()=>{active=false}},[]);
 return <section className="sg-release"><small className="eyebrow">RELEASE CONTROL / V16</small><h3>Release Acceptance</h3><p className="os-note">Candidat de recherche privée. Promotion et trading réel bloqués.</p>{e&&<p role="status">{e}</p>}{r&&<><div className="result-metrics"><div><small>Mode</small><strong>Simulation</strong></div><div><small>HFT natif</small><strong>Isolé</strong></div><div><small>Déploiement réel</small><strong>Non validé</strong></div></div><div className="scroll"><table><thead><tr><th>Contrôle</th><th>État</th><th>Condition restante</th></tr></thead><tbody>{r.gates.map(g=><tr key={g.id}><td>{g.title}</td><td>{g.state==='blocked'?'Bloqué':g.state==='implemented'?'Implémenté':'CI à vérifier'}</td><td style={{whiteSpace:'normal',minWidth:180}}>{g.detail}</td></tr>)}</tbody></table></div></>}</section>
}
