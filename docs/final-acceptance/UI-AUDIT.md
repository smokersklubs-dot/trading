# Audit de l'interface

## Ce qui a été vérifié ici

| Vérification | Résultat |
|---|---|
| `npm ci` (lockfile) | OK |
| `npm run build` (Vite 7.3.8) | OK — 46 modules, JS 490 kio (148 kio gzip), CSS 19 kio |
| `npm audit --omit=dev` | 0 vulnérabilité |
| Étiquetage simulation | 15 des 17 composants contiennent des mentions explicites synthétique / démo / simulation |

## Ce qui n'a pas pu être vérifié ici

Docker n'est pas disponible sur la machine d'audit (Windows) : impossible de lancer la pile complète (PostgreSQL + API + terminal) et donc de cliquer chaque bouton en local. La CI exécute des tests navigateur Playwright/Chromium sur la pile Docker pour F02, F04–F08 et V8–V16 (`tests/browser_*.py`) ; ces tests sont verts sur la PR #29. **Pas de capture d'écran tablette/mobile produite dans cet audit.**

## Couverture fonctionnelle par rapport à la liste demandée

| Écran demandé | État |
|---|---|
| Dashboard général | Partiel (centre de contrôle) |
| Marchés et graphiques | Oui (`MarketChart`, lightweight-charts) |
| Strategy Studio | Oui (constructeur de règles V5) |
| Alpha Tournament | Oui (`AlphaTournamentV20`, lecture seule, étiqueté synthétique / non connecté au runtime) |
| Data Warehouse | Oui (`Warehouse`, V8 `MarketDataV8`) |
| Opportunity Scanner | Oui (`OpportunityV9`) |
| AI Research Center | Oui (`AIResearch`, `ResearchLabV14`) |
| Bot Supervisor | Oui (`BotControlV12`) — intentions synthétiques |
| Paper Trading Desk | Oui (`PaperDesk`, `RealtimeV15`) |
| Portfolio Intelligence | Partiel (vue portefeuille V7/V12) |
| Risk Management | Partiel (haltes, expositions dans V12/V13) |
| Actualités économiques | **Absent** (V17 en CLI) |
| Centre de sécurité | Oui (`SecurityCenter`) |
| Journal des opérations | Oui (journal) |
| Paramètres système | Partiel (`ReleaseV16`) |
| Rapports quotidiens | Oui (`ReportsV20` : quotidien / hebdo / mensuel, export Markdown/JSON local, « non disponible » jamais 0) |

## Recommandations

1. Ajouter l'écran Actualités (V17) et les vues V18/V19 ; Alpha Tournament et Rapports sont livrés (animations désactivées si « réduire les animations »).
2. Navigation : la barre ne couvre que 6 ancres d'une page unique très longue ; passer à une navigation par sections.
3. Découper le bundle (import dynamique par écran).
4. Campagne de captures desktop / tablette 768 px / mobile 375 px sur la pile Docker locale (`tests/browser_*` peut être étendu).
