# Checklist de qualification

✅ fait et prouvé · 🟡 partiel · ❌ non fait · ⛔ bloqué (décision ou accès du propriétaire)

| # | Critère (§15) | État | Preuve / blocage |
|---|---|---|---|
| 1 | Installation reproductible | 🟡 | Dépendances épinglées, `setup_local.py`, CI Docker verte ; installation sur la machine cible non faite |
| 2 | Interface fonctionnelle | 🟡 | Build OK, tests navigateur CI verts ; écrans Alpha Tournament + Rapports livrés ; V17–V19 absents (BUG-003) |
| 3 | Aucun bug critique connu non résolu | 🟡 | Seul critique : HFT natif, **en quarantaine** hors runtime (BUG-005) |
| 4 | Aucun risque critique de sécurité connu | ✅ | SECURITY-AUDIT.md (risques résiduels moyens listés) |
| 5 | Tests critiques réussis | ✅ | 242/242 sous Linux @ `2e7b4e3` |
| 6 | Données historiques réelles autorisées | ⛔ | Autorisation écrite Kraken à demander par le propriétaire |
| 7 | Backtests reproductibles | 🟡 | Plan haché, exécution déterministe, testé sur synthétique ; aucune campagne réelle |
| 8 | Rapports financiers vérifiables | 🟡 | Métriques V20 + module de rapports avec réconciliation ; pas de données réelles |
| 9 | Portefeuille partagé opérationnel | 🟡 | V12 réconcilié et testé ; alimenté par intentions synthétiques (BUG-004) |
| 10 | Supervision des bots | 🟡 | Arbitrage, conflits, haltes, refus implémentés (V12) ; détection de dérive/régime à connecter aux résultats V20 |
| 11 | Reporting quotidien | 🟡 | Moteur livré et testé ; planification à installer sur la cible |
| 12 | Sauvegardes et récupération validées | 🟡 | Validées en CI ; restauration réelle sur cible ❌ |
| 13 | Fonctionnement continu démontré | ❌ | Endurance 24 h / 7 j à lancer sur la cible |
| 14 | Aucun argent réel engagé | ✅ | Aucune route d'ordre, aucune clé, drapeaux figés |
| 15 | RD-Agent installé en isolement | ⛔ | Décision environnement + budget LLM |
| 16 | Déploiement privé VPS/Coolify | ⛔ | Accès VPS requis |
| 17 | Audit indépendant | ❌ | Relecteur tiers requis |
| 18 | Observation paper 90–180 jours | ❌ | Commence après 6, 9, 13, 16 |
