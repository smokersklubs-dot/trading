import React,{useEffect,useState} from 'react';
const intervals=[['1','1 s'],['5','5 s'],['60','1 min'],['180','3 min'],['300','5 min'],['900','15 min'],['1800','30 min'],['3600','1 h'],['14400','4 h'],['86400','1 j']];
const fmt=x=>typeof x==='number'?x.toLocaleString('fr-FR'):'—';
const ts=x=>{try{return new Date(Number(BigInt(x)/1000000n)).toISOString().replace('T',' ').slice(0,19)+' UTC'}catch{return '—'}};
export default function MarketDataV8({api}){
 const [status,S]=useState(null),[error,E]=useState(''),[busy,B]=useState(false),[symbol,P]=useState('BTC/USD'),[period,T]=useState('1');
 async function reload(){B(true);E('');try{S(await api('/api/market-data-v8/status'))}catch(e){S(null);E(e.message)}finally{B(false)}}
 useEffect(()=>{reload()},[]);
 const r=status?.reports?.find(x=>x.symbol===symbol);
 return <section className="market-v8"><div className="line"><div><small className="eyebrow">MARKET INTELLIGENCE / V8</small><h3>Market Data Center</h3></div><span className="mode">FLUX NON CONNECTÉ</span></div>
 <p className="os-note">Inspection d’archives uniquement. Aucun prix en temps réel ni ordre réel. Une capture observée ne prouve pas l’exhaustivité du flux.</p>
 <div className="line"><label>Marché <select aria-label="Marché V8" value={symbol} onChange={e=>P(e.target.value)}><option>BTC/USD</option><option>ETH/USD</option></select></label><button disabled={busy} onClick={reload}>Actualiser les archives</button></div>
 {error&&<p role="status">{error}</p>}
 {!r?<p className="empty-state">{busy?'Chargement…':'Aucune capture publiée. L’opérateur peut lancer la démonstration V8 hors ligne.'}</p>:r.capture_state==='summary_unavailable'?<p className="empty-state">Résumé invalide ou inaccessible.</p>:<>
 <p className="v8-source">{r.source==='synthetic_fixture'?'Données synthétiques — aucune cotation réelle':'Capture Kraken archivée — droits déclarés par opérateur'} · {r.capture_state==='closed_observed_window'?'Fenêtre observée clôturée':'Capture incomplète / lacune'} · {ts(r.last_recv_ns)}</p>
 <div className="result-metrics">{[['Événements',fmt(r.events)],['Transactions',fmt(r.trades)],['Messages carnet',fmt(r.book_updates)],['Checksums valides',fmt(r.checksums_ok)],['Lacunes',fmt(r.gaps)],['Fichiers vérifiés',fmt(r.verified_files)],['Parquet',fmt(r.stored_bytes)+' octets'],['Délai observé p95',r.observed_delay_p95_ms==null?'—':fmt(r.observed_delay_p95_ms)+' ms']].map(([k,v])=><div key={k}><small>{k}</small><strong>{v}</strong></div>)}</div>
 <div className="grid"><section><h3>Dernier carnet archivé · L2</h3><p>Observation : {ts(r.last_book?.observed_ns)}. Jamais un carnet temps réel.</p><div className="grid v8-book">{['bids','asks'].map(side=><div key={side} className="scroll"><table><thead><tr><th>{side==='bids'?'Bid':'Ask'}</th><th>Qté</th></tr></thead><tbody>{(r.last_book?.[side]||[]).map(([p,q],i)=><tr key={i}><td className={side==='bids'?'positive':'negative'}>{p}</td><td>{q}</td></tr>)}</tbody></table></div>)}</div></section>
 <section><h3>Couverture multi-timeframe</h3><div className="scroll"><table><thead><tr><th>Intervalle</th><th>Bougies observées</th></tr></thead><tbody>{intervals.map(([k,n])=><tr key={k}><td>{n}</td><td>{fmt(r.bar_counts?.[k])}</td></tr>)}</tbody></table></div></section></div>
 <div className="line"><h3>Bougies archivées</h3><select aria-label="Intervalle V8" value={period} onChange={e=>T(e.target.value)}>{intervals.map(([k,n])=><option key={k} value={k}>{n}</option>)}</select></div>
 <div className="scroll"><table><thead><tr><th>Début UTC</th><th>Open</th><th>High</th><th>Low</th><th>Close</th><th>Volume</th></tr></thead><tbody>{(r.recent_bars?.[period]||[]).map(x=><tr key={x.start_ns}><td>{ts(x.start_ns)}</td><td>{x.open}</td><td>{x.high}</td><td>{x.low}</td><td>{x.close}</td><td>{x.volume}</td></tr>)}</tbody></table></div>
 {!(r.recent_bars?.[period]||[]).length&&<p>Aucune fenêtre complète avec transactions pour cet intervalle.</p>}
 <p>Le délai observé inclut l’écart d’horloge. Les fenêtres vides ou interrompues ne sont pas inventées.</p></>}
 </section>
}
