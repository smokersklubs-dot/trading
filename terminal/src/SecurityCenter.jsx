import React,{useEffect,useState} from 'react';
export default function SecurityCenter({api}){
 const [report,R]=useState(null),[err,E]=useState(''),[busy,B]=useState(false);
 useEffect(()=>{let alive=true,inflight=false;
 async function refresh(){if(inflight)return;inflight=true;B(true);try{const s=await api('/api/security/status');if(alive){R(s);E('')}}catch(e){if(alive){R(null);E(e.message)}}finally{inflight=false;if(alive)B(false)}}
 refresh();const timer=setInterval(refresh,15000);return()=>{alive=false;clearInterval(timer)}
 },[]);
 const status=x=>x?.state||'inconnu';
 return <section><h3>Security & Reliability Center · F08</h3><p className="os-note">Environnement privé, simulation uniquement. Flux réel bloqué. Exécution externe des agents non vérifiée.</p>
 {err&&<p role="status">Supervision indisponible : {err}</p>}
 {!report?<p>{busy?'Vérification…':'Aucun statut vérifié.'}</p>:<>
 <div className="os-status"><div><small>PostgreSQL</small><strong>{report.database}</strong><small>Rôle : {report.database_role}</small></div><div><small>Moniteur indépendant</small><strong>{status(report.monitor)}</strong><small>Dernier signal : {report.monitor.age_seconds??'—'} s</small></div><div><small>Worker recherche</small><strong>{status(report.worker)}</strong><small>Dernier signal : {report.worker.age_seconds??'—'} s</small></div><div><small>File d'expériences</small><strong>{report.queued} en attente</strong><small>{report.expired_jobs} baux expirés</small></div><div><small>Flux de marché</small><strong>Bloqué</strong><small>Replay synthétique</small></div><div><small>Agents Claude / Codex</small><strong>Non lancés</strong><small>Paquets d'isolation préparés</small></div></div>
 <p>API : {report.api_limits.requests_per_peer_per_minute} requêtes/min/client, {report.api_limits.requests_total_per_minute} au total, {report.api_limits.concurrent} traitements simultanés.</p><p>Authentification : limitation après {report.api_limits.auth_failures_per_minute} échecs/minute. Les compteurs locaux sont réinitialisés au redémarrage.</p>
 </>}
 <p>Ordres réels : désactivés</p><p>Audit indépendant, MFA et accès privé distant restent à vérifier. Moniteur de services ≠ surveillance d'un marché réel.</p></section>
}
