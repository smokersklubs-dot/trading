import React,{useEffect,useState} from 'react';
import './quant-motion.css';
import {useProgress,num,fr,eur,pct,timeUtc,dateUtc,linePath,niceRange} from './quantMotion.js';

const SOURCE={synthetic_fixture:'Synthétique',historical_replay:'Relecture historique revue'};
const REGIME={bull:'Haussier',bear:'Baissier',range:'Range',high_volatility:'Volatilité élevée',crash_proxy:'Krach (proxy)'};
const SIGNAL={sharp_drop:'chute brutale',sharp_rise:'hausse brutale',breakout_up:'cassure haussière',breakdown:'cassure baissière',volume_spike:'pic de volume'};
const RESPONSE={paper_buy:'achat fictif',refused:'refusé par le risque',no_strategy_entry_signal:'aucune stratégie ne confirme',not_filled:'non exécuté'};
const INTENT={buy:'Achat',sell:'Vente',hold:'Conserver',abstain:'Abstention'};
const STATUS={active:'actif',paused:'en pause',disabled:'désactivé (dérive)'};
const KIND={buy_fill:'Achat fictif',sell_fill:'Vente fictive',refused:'Refus',global_halt:'Arrêt global',kill_switch:'Arrêt d’urgence',data_gap:'Trou de données',feed_stale:'Flux en retard',feed_resumed:'Flux repris',decision:'Décision',opportunity:'Scanner',learning_run:'Apprentissage',selection_applied:'Sélection appliquée',bot_disabled:'Bot désactivé',risk_block:'Blocage risque',resumed:'Reprise opérateur',initial_selection:'Sélection initiale',session_started:'Session démarrée'};

function Equity({points,id}){
 if(!points||points.length<2)return <p className="qm-empty">Pas encore assez d’instantanés pour tracer l’équité.</p>;
 const W=1000,H=240,eq=points.map(p=>num(p.equity_eur));const [lo,hi]=niceRange(eq);const y=v=>H-(v-lo)/(hi-lo)*H;
 const path=linePath(eq,lo,hi,W,H),up=eq.at(-1)>=eq[0],c=up?'var(--sg-positive)':'var(--sg-negative)';
 const ticks=[0,1,2,3].map(i=>hi-(hi-lo)*(i+.5)/4);
 return <div className="qm-chart" key={id}>
  <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" style={{height:H}} role="img" aria-label={`Équité de ${fr(eq[0])} à ${fr(eq.at(-1))} euros`}>
   <defs><linearGradient id="qm-at-grad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={up?'#75D8AA':'#FF9298'} stopOpacity=".2"/><stop offset="1" stopColor={up?'#75D8AA':'#FF9298'} stopOpacity="0"/></linearGradient></defs>
   {ticks.map(v=><line key={v} x1="0" x2={W} y1={y(v)} y2={y(v)} stroke="#16222A" vectorEffect="non-scaling-stroke"/>)}
   <path className="qm-fade" d={path+` L${W} ${H} L0 ${H} Z`} fill="url(#qm-at-grad)"/>
   <path className="qm-draw" d={path} fill="none" stroke={c} strokeWidth="2.2" vectorEffect="non-scaling-stroke"/>
  </svg>
  {ticks.map(v=><span key={v} className="qm-axis" style={{top:Math.max(0,Math.min(H-18,y(v)-8))}}>{fr(v,0)} €</span>)}
  <div className="qm-line" style={{fontSize:11,color:'var(--sg-dim)'}}><span className="qm-mono">{dateUtc(points[0].ts)}</span><span className="qm-mono">{dateUtc(points.at(-1).ts)}</span></div>
 </div>;
}

function describe(e){
 if(e.kind==='buy_fill'||e.kind==='sell_fill')return `${e.bot} · ${e.symbol} · ${e.variant||'—'} · ${fr(num(e.qty)??0,6)} @ ${fr(num(e.price)??0)} €${e.pnl!=null?` · P&L ${eur(num(e.pnl))}`:''}${e.reason?` · ${e.reason}`:''}`;
 if(e.kind==='refused')return `${e.bot} · ${e.symbol} · ${e.reason}`;
 if(e.kind==='learning_run')return `${e.evaluated} variantes évaluées · ${e.eligible??0} éligibles · ${e.changes?(e.mode==='auto_paper'?'appliqué (paper)':'proposition en attente'):'inchangé'}`;
 if(e.kind==='opportunity')return `${e.symbol} · ${(e.signals||[]).map(x=>SIGNAL[x]||x).join(', ')} · ${e.return_pct==null?'':fr(e.return_pct,2)+' %'} · volume ×${e.volume_ratio==null?'n/d':fr(e.volume_ratio,1)} → ${RESPONSE[e.response]||e.response}${e.refusal_reasons?.length?' ('+e.refusal_reasons.join(', ')+')':''}`;
 if(e.kind==='data_gap')return `${Math.round((e.missing_seconds||0)/3600)} h manquantes — jamais comblées`;
 return e.reason||e.bot||'';
}

export default function AutonomousTrader({api,auth}){
 const [decisions,setDecisions]=useState([]),[data,setData]=useState(null),[curve,setCurve]=useState(null),[journal,setJournal]=useState([]),[error,setError]=useState(''),[msg,setMsg]=useState(''),[busy,setBusy]=useState(false);
 async function load(){try{const s=await api('/api/trader/status');setData(s);if(s.configured){const [c,j,d]=await Promise.all([api('/api/trader/equity'),api('/api/trader/journal?limit=60'),api('/api/trader/journal?limit=200&decisions=true')]);setCurve(c.points);setJournal(j.events);setDecisions(d.events.filter(e=>e.kind==='decision'&&e.intent!=='abstain').slice(0,12))}setError('')}catch(e){setError(e.message)}}
 useEffect(()=>{load();const id=setInterval(load,15000);return()=>clearInterval(id)},[]);
 const v=data?.session,t=useProgress(v?v.cursor_ts:'none',1400);
 async function kill(){if(!window.confirm('Arrêt d’urgence : les nouvelles entrées seront bloquées au prochain événement de marché traité. Les sorties fictives attendront un prix exécutable et une liquidité suffisante. La reprise se fait uniquement en ligne de commande. Confirmer ?'))return;
  setBusy(true);try{await api('/api/trader/kill',auth,{});setMsg('Arrêt d’urgence enregistré : appliqué au prochain événement de marché traité.');await load()}catch(e){setError(e.message)}finally{setBusy(false)}}
 const pnl=v?num(v.equity_eur)-num(v.initial_eur):null;
 const expo=v&&num(v.equity_eur)?num(v.marked_exposure_eur)/num(v.equity_eur)*100:null;
 const active=v?v.bots.filter(b=>b.variant&&b.status==='active').length:0,mk=v?.market;
 const refusals=v?Object.entries(v.stats.refusals||{}).sort((a,b)=>b[1]-a[1]):[];
 return <section className="qm" aria-labelledby="qm-trader-title">
  <div className="qm-head qm-rise"><div>
   <div className="qm-tags"><small className="qm-eyebrow">SKLUBS AUTONOMOUS TRADER · PAPER</small>
    {v&&<span className="qm-pill">{SOURCE[v.source]||v.source}</span>}
    <span className="qm-pill is-info">Capital réel 0 € · aucun ordre réel</span></div>
   <h3 id="qm-trader-title">Autonomous Trader</h3>
   <p>Observe les bougies clôturées, décide (achat, vente ou abstention) avec les variantes V20 sélectionnées, contrôle le risque, exécute des ordres fictifs sur un portefeuille partagé de 10 000 € et réapprend sur le passé uniquement.</p></div>
   {v&&<div className="qm-controls"><button type="button" className="qm-ghost" style={{borderColor:'#4a2a2d',color:'var(--sg-negative)'}} disabled={busy||v.kill} onClick={kill}>{v.kill?'Arrêt d’urgence actif':'Arrêt d’urgence'}</button></div>}
  </div>
  {error&&<div role="status" className="qm-warn"><strong>Indisponible</strong><p>{error}</p></div>}
  {msg&&<p role="status" className="qm-warn"><strong>{msg}</strong></p>}
  {data&&!data.configured&&<div className="qm-panel"><h4>Aucune session configurée</h4><p>Lancer une session paper hors dépôt, puis définir <code>TRADER_DB</code> pour le terminal :</p><pre className="qm-mono" style={{whiteSpace:'pre-wrap',fontSize:12}}>python -m trader run --db ~/.sklubs/trader.db --synthetic demo-effect</pre></div>}
  {v&&<>
   {(v.halt||v.kill||v.daily_block)&&<div className="qm-warn" role="status"><strong>{v.kill?'Arrêt d’urgence opérateur':v.halt?`Arrêt global : ${v.halt}`:'Entrées bloquées : perte journalière'}</strong><p>Aucune nouvelle entrée. {v.kill||v.halt?<>Reprise uniquement par l’opérateur : <span className="qm-mono">python -m trader resume --db … --confirm</span></>:<>Le blocage journalier sera réévalué au prochain jour UTC.</>}</p></div>}
   <div className="qm-kpis">
    {[['Équité fictive',eur(num(v.equity_eur)*t+num(v.initial_eur)*(1-t)),'qm-big'],['P&L cumulé',eur(pnl*t),'qm-big '+(pnl>=0?'pos':'neg')],['Exposition marquée',expo==null?'non disponible':fr(expo*t,1)+' %','qm-big'],
      ['Ordres fictifs',String(Math.round(v.orders*t)),'qm-big'],['Drawdown max.',fr(num(v.max_drawdown_pct)*t,2)+' %','qm-big'],['Frais + glissement',eur((num(v.fees_eur)+num(v.slippage_eur))*t),'qm-big']]
     .map(([l,val,c],i)=><article key={l} className="qm-card qm-rise" style={{animationDelay:(.05+i*.05).toFixed(2)+'s'}}><small>{l}</small><span className={c}>{val}</span></article>)}
   </div>
   <div className="qm-tiles qm-rise" style={{animationDelay:'.3s',margin:'14px 0'}}>
    <div className={'qm-tile'+(v.feed?.stale?' is-bad':'')}><small>Flux marché</small><strong style={{fontSize:14}}>{v.feed?.connected_live?'Connecté':'Non connecté'}</strong><small>{v.feed?.mode==='synthetic_fixture'?'fixture synthétique':v.feed?.mode==='local_reviewed_files'?'fichiers locaux revus':v.feed?.mode}{v.feed?.stale?' · en retard':''}</small></div>
    <div className="qm-tile"><small>Bots actifs</small><strong>{active}/10</strong><small>{active?'variantes retenues en développement':'aucune variante retenue : liquidités'}</small></div>
    <div className="qm-tile"><small>Régime (BTC, barres clôturées)</small><strong style={{fontSize:14}}>{mk?.regime?(REGIME[mk.regime]||mk.regime):'non disponible'}</strong><small>corrélation BTC/ETH {mk?.correlation==null?'n/d':fr(mk.correlation,2)}</small></div>
    <div className="qm-tile"><small>Volatilité récente / référence</small><strong style={{fontSize:14}}>{mk?.vol_ratio?`BTC ${mk.vol_ratio.BTC==null?'n/d':fr(mk.vol_ratio.BTC,2)} · ETH ${mk.vol_ratio.ETH==null?'n/d':fr(mk.vol_ratio.ETH,2)}`:'non disponible'}</strong><small>refus au-delà de {v.limits.vol_spike_ratio??'—'}×{mk?.news_block?` · news : ${mk.news_block}`:''}</small></div>
    <div className={'qm-tile'+(v.pending_intents?.some(x=>x.reason==='risk_exit')?' is-bad':'')}><small>Exécution papier</small><strong style={{fontSize:14}}>{v.execution_mode==='bid_ask_fixture'?'Prix achat/vente fictifs':'Ouverture suivante'}</strong><small>{v.execution_mode==='bid_ask_fixture'?`bid/ask synthétiques · aucune cotation réelle${v.pending_intents?.length?` · ${v.pending_intents.length} intention(s) en attente`:''}`:'modèle sur bougies clôturées'}</small></div>
   </div>
   <div className="qm-panel qm-rise" style={{animationDelay:'.35s'}}>
    <div className="qm-panel-head"><div className="qm-stack"><h4>Équité du portefeuille partagé</h4><small>Dernière bougie traitée : {timeUtc(v.cursor_ts)} UTC · intervalle {v.interval_min>=1440?'1 j':v.interval_min+' min'} · {v.label}</small></div></div>
    <Equity points={curve} id={v.cursor_ts}/>
   </div>
   <div className="qm-panel qm-rise" style={{animationDelay:'.45s'}}><h4>Superviseur — 10 groupes de bots</h4>
    <div className="scroll"><table className="qm-table"><thead><tr><th>Bot</th><th>Variante</th><th>Statut</th><th>Positions</th><th>Réalisé</th><th>Latent</th><th>Trades</th><th>Pertes consécutives</th><th title="Fenêtre de développement passée, pas une prévision">Preuve in-sample</th></tr></thead>
     <tbody>{v.bots.map(b=><tr key={b.bot}><td>{b.bot}</td><td className="qm-mono">{b.variant||'— (liquidités)'}</td><td><span className={'qm-badge '+(!b.variant&&b.status==='active'?'wait':b.status==='active'?'ok':b.status==='disabled'?'bad':'wait')}>{!b.variant&&b.status==='active'?'non évalué':(STATUS[b.status]||b.status)}</span>{b.disabled_reason&&<small> {b.disabled_reason}</small>}</td>
      <td>{b.positions.join(', ')||'—'}</td><td style={{color:num(b.realized_eur)<0?'var(--sg-negative)':num(b.realized_eur)>0?'var(--sg-positive)':undefined}}>{eur(num(b.realized_eur))}</td><td>{eur(num(b.unrealized_eur))}</td><td>{b.closed} ({b.wins} G / {b.losses} P)</td><td>{b.consecutive_losses}</td><td>{b.evidence?`${b.evidence.closed_trades} trades · ${b.evidence.net_per_trade_pct==null?'n/d':pct(b.evidence.net_per_trade_pct,2)}/trade · DD ${fr(b.evidence.max_drawdown_pct,1)} %`:'—'}</td></tr>)}</tbody></table></div>
   </div>
   <div className="qm-two">
    <div className="qm-panel qm-rise" style={{animationDelay:'.55s'}}><h4>Risque et décisions</h4>
     <div className="qm-tiles">
      <div className="qm-tile"><small>Entrées / sorties</small><strong>{v.stats.entries} / {v.stats.exits}</strong></div>
      <div className="qm-tile"><small>Abstentions</small><strong>{v.stats.abstentions}</strong></div>
      <div className="qm-tile"><small>Trous de données</small><strong>{v.stats.gaps}</strong></div>
      <div className="qm-tile"><small>Détections scanner</small><strong>{v.stats.opportunities??0}</strong></div>
      <div className={'qm-tile'+(refusals.length?' is-bad':'')}><small>Entrées refusées</small><strong>{refusals.reduce((a,[,n])=>a+n,0)}</strong></div>
     </div>
     {refusals.length>0&&<div className="qm-warn"><strong>Motifs de refus</strong><ul>{refusals.slice(0,6).map(([k,n])=><li key={k}>{k} : {n}</li>)}</ul></div>}
     <small>Limites : slot {pct(num(v.limits.slot_fraction)*100,1)} · exposition {pct(num(v.limits.max_exposure)*100,0)} · symbole {pct(num(v.limits.symbol_cap)*100,0)} · arrêt drawdown {pct(num(v.limits.drawdown_halt)*100,0)} · perte jour {pct(num(v.limits.daily_loss_limit)*100,1)} · coûts {v.limits.fee_bps}+{v.limits.slippage_bps} pb ({v.limits.cost_reference})</small>
    </div>
    <div className="qm-panel qm-rise" style={{animationDelay:'.6s'}}><h4>Apprentissage</h4>
     <div className="qm-tiles"><div className="qm-tile"><small>Mode</small><strong style={{fontSize:14}}>{v.learning.mode==='auto_paper'?'Automatique (paper)':'Proposition + validation'}</strong></div><div className="qm-tile"><small>Ré-sélections / appliquées</small><strong>{v.learning.runs} / {v.learning.applied}</strong></div></div>
     {v.learning.proposal?<div className="qm-warn"><strong>Proposition en attente de validation opérateur</strong><ul>{Object.entries(v.learning.proposal.selected).map(([b,id])=><li key={b}>{b} → <span className="qm-mono">{id}</span></li>)}{!Object.keys(v.learning.proposal.selected).length&&<li>Aucune variante éligible : tout en liquidités</li>}</ul><p className="qm-mono">python -m trader approve-learning --db … · reject-learning</p></div>
      :<small>Aucune proposition en attente. Ré-sélection sur fenêtre glissante passée uniquement, coûts normaux et doublés.</small>}
    </div>
   </div>
   <div className="qm-panel qm-rise" style={{animationDelay:'.61s'}}><h4>Scanner d’opportunités</h4>
    <small>Chute ou hausse brutale (≥ 2,5 écarts-types), cassure du plus haut/bas 20 bougies, pic de volume (≥ 2,5× la médiane) — sur bougies clôturées. Une détection n’est pas un achat : stratégie et risque décident.</small>
    {(()=>{const ops=journal.filter(e=>e.kind==='opportunity').slice(0,8);return ops.length?<div className="scroll"><table className="qm-table"><tbody>{ops.map((e,i)=><tr key={i}><td className="qm-mono">{timeUtc(e.ts)}</td><td><span className={'qm-badge '+(e.response==='paper_buy'?'ok':e.response==='refused'?'bad':'wait')}>{RESPONSE[e.response]||e.response}</span></td><td style={{whiteSpace:'normal'}}>{describe(e)}</td></tr>)}</tbody></table></div>:<p className="qm-empty">Aucune détection récente dans le journal.</p>})()}
   </div>
   <div className="qm-panel qm-rise" style={{animationDelay:'.63s'}}><h4>Pourquoi le robot agit</h4>
    <small>Gain attendu : non calibré (aucune prévision affichée). Les chiffres in-sample viennent de la fenêtre d’apprentissage passée.</small>
    {!decisions.length&&<p className="qm-empty">Aucune décision d’achat ou de vente récente : le robot s’abstient.</p>}
    <div className="scroll"><table className="qm-table"><thead><tr><th>Bougie</th><th>Intention</th><th>Bot · actif</th><th>Motif</th><th>Régime</th><th>In-sample / trade</th><th>Montant · perte max.</th></tr></thead>
     <tbody>{decisions.map((e,i)=><tr key={i}><td className="qm-mono">{timeUtc(e.ts)}</td><td><span className={'qm-badge '+(e.intent==='buy'?'ok':e.intent==='sell'?'no':'wait')}>{INTENT[e.intent]||e.intent}</span></td><td>{e.bot} · {e.symbol}</td><td>{e.reason}</td>
      <td>{e.context?.regime?(REGIME[e.context.regime]||e.context.regime):'n/d'}</td><td>{e.context?.in_sample_net_per_trade_pct==null?'n/d':pct(e.context.in_sample_net_per_trade_pct,2)}</td><td>{e.size_eur?`${eur(num(e.size_eur))} · ${eur(num(e.max_loss_eur))}`:'—'}</td></tr>)}</tbody></table></div>
   </div>
   <div className="qm-panel qm-rise" style={{animationDelay:'.66s'}}><h4>Journal des décisions</h4>
    {!journal.length&&<p className="qm-empty">Journal vide.</p>}
    <div className="scroll"><table className="qm-table"><tbody>{journal.map((e,i)=><tr key={i}><td className="qm-mono">{timeUtc(e.ts)}</td><td><span className={'qm-badge '+(e.kind==='buy_fill'?'ok':e.kind==='sell_fill'?'no':e.kind==='refused'||e.kind.includes('halt')||e.kind==='kill_switch'?'bad':'wait')}>{KIND[e.kind]||e.kind}</span></td><td style={{whiteSpace:'normal'}}>{describe(e)}</td></tr>)}</tbody></table></div>
   </div>
  </>}
 </section>;
}
