import React from 'react';
const capabilities=[
 ['01','Market intelligence','Archives, carnet L2, chutes et rebonds.'],
 ['02','Strategy laboratory','Hypothèses quantitatives et validation chronologique.'],
 ['03','Execution research','Frais, profondeur, latences et exécutions simulées.'],
 ['04','Bot operations','Capital virtuel commun, réservations et journal de risque.'],
 ['05','AI research','Expériences Optuna et propositions soumises à revue humaine.'],
 ['06','Private infrastructure','Contrôles de reprise, persistance et supervision.']
];
export function LandingV16({children}){
 return <div className="sg-landing">
  <section className="sg-hero"><div className="sg-hero-copy"><small className="eyebrow">SKLUBS QUANT OS / PRIVATE RESEARCH</small><h2>La recherche<br/>avant le risque<span>.</span></h2><p>Un laboratoire quantitatif unifié pour analyser les marchés, étudier les stratégies et simuler leurs exécutions.</p><div className="sg-hero-actions"><a className="sg-cta" href="#operator-access">Accéder au terminal</a><a href="#sg-capabilities">Explorer les modules</a></div><div className="sg-provenance">PILOTE SYNTHÉTIQUE · AUCUN ORDRE RÉEL</div></div>
  <div className="sg-access" id="operator-access">{children}</div></section>
  <section id="sg-capabilities"><small className="eyebrow">ONE WORKSPACE / SIX DOMAINS</small><h2>Une infrastructure de recherche cohérente.</h2><div className="sg-capabilities">{capabilities.map(([id,n,d])=><article key={id}><small className="sg-code">{id} / MODULE</small><h3>{n}</h3><p>{d}</p></article>)}</div></section>
  <section className="sg-method"><small className="eyebrow">RESEARCH PROTOCOL</small><h2>Observer. Tester. Vérifier.</h2><div className="sg-method-grid">{[['Données','Provenance et intégrité contrôlées.'],['Recherche','Séparation des périodes et conservation des échecs.'],['Simulation','Comptabilité et restrictions de risque.'],['Revue','Validation indépendante avant promotion.']].map(([n,d],i)=><div key={n}><small className="sg-code">0{i+1}</small><h3>{n}</h3><p>{d}</p></div>)}</div></section>
  <section className="sg-faq"><h2>Questions fréquentes</h2>{[['Est-ce un service de trading réel ?','Non. Les flux réels ne sont pas connectés au moteur de simulation et aucun ordre réel n’est disponible.'],['Les résultats garantissent-ils un rendement ?','Non. Les tests synthétiques valident des comportements logiciels, pas une rentabilité.'],['Les agents peuvent-ils agir sur le capital ?','Non. Les propositions restent soumises à une revue humaine.'],['Le cloud est-il déjà déployé ?','Non. La configuration privée de staging doit être validée sur le serveur cible.']].map(([q,a])=><details key={q}><summary>{q}</summary><p>{a}</p></details>)}</section>
  <footer className="sg-footer"><b>SKLUBS QUANT OS</b><span>Signal Graphite · Recherche privée · V16</span></footer>
 </div>
}
export const groups=[
 {name:'01 / MARKET INTELLIGENCE',tabs:['Data Warehouse','Market Data Center','Opportunity Radar','Scalping Terminal','Day Trading Terminal']},
 {name:'02 / BOT & EXECUTION',tabs:['Autonomous Trader','Bot Control Center','Execution Analytics','Real-Time Paper Trading','Paper Trading','Portfolio Engine','Replay Studio']},
 {name:'03 / STRATEGY RESEARCH',tabs:['Alpha Tournament','Référence d’exécution V20','Strategy Marketplace','Experiment Manager','AI Research Center','AI Supervisor']},
 {name:'04 / CONTROL',tabs:['Rapports','Security Center','Release Acceptance']}
];
