# CyberTabletop AI

Prototype de fin de module Master 2 AI Systems Engineering, réalisé par Khadija Zaafa et Israa. La plateforme simule des décisions de réponse à des incidents dans des organisations fictives. Les actions décrites restent dans le journal de l’exercice.

Le [guide Windows](README_EXECUTION_WINDOWS.md) donne les commandes pour démarrer la démo puis configurer PostgreSQL, Ollama, Groq et le RAG.

## Parcours

- Participant · créer un compte depuis la page de connexion, choisir un incident, un secteur, une difficulté et 2 à 8 événements. Décider en texte libre, reprendre l’exercice depuis l’historique, consulter l’évaluation et télécharger le PDF.
- Encadrant · consulter les exercices, scores, statistiques et rapports de l’ensemble des participants et lancer la comparaison des modèles.
- Administrateur · créer les comptes et consulter les résultats agrégés, les rapports et la comparaison.

Incidents couverts · ransomware, phishing, fuite de données, compromission de compte administrateur, DDoS et indisponibilité de système.

## Architecture

React, Axios et Recharts communiquent avec FastAPI via le proxy local de Vite. L’API valide les entrées avec Pydantic, vérifie les jetons JWT et les droits, et stocke les mots de passe sous forme de hachage Argon2. SQLAlchemy gère PostgreSQL. La démo utilise SQLite. Alembic fournit la migration initiale. Les tables couvrent les utilisateurs, scénarios, simulations, événements, décisions, évaluations et rapports.

LangGraph valide le scénario et s’interrompt avant chaque décision. Le nœud de simulation produit une observation qui accompagne l’événement suivant. Les constats de base restent cohérents avec les choix précédents. Après le dernier événement, une transition conditionnelle exécute l’évaluation et le post-mortem. Le checkpoint et les données de la décision sont enregistrés dans la même transaction. Une répétition de la même décision est idempotente. Une décision différente sur un événement déjà traité reçoit HTTP 409.

Les modes `groq` et `ollama` imposent leur fournisseur pour les quatre agents et propagent les échecs à l’interface. `LLM_MODE=auto` privilégie Groq pour le scénario, l’analyse et le rapport, et Ollama pour les observations. Le routeur essaie l’autre fournisseur en cas d’échec, de quota, de refus du filtre défensif ou de JSON invalide. Les réponses sont validées côté serveur. En cas d’indisponibilité des deux fournisseurs, chaque sortie de remplacement est identifiée comme une démo déterministe. La démo construit les événements à partir de modèles de texte et détecte des actions formulées dans les décisions pour produire une observation et une question de suivi. Cette lecture par règles couvre les formulations courantes et peut demander une clarification pour les décisions ambiguës. Utilisez des textes et des organisations fictifs, car le mode auto peut transmettre les entrées et les extraits sélectionnés à Groq.

Le pipeline RAG contrôle les documents, extrait chaque page avec PyMuPDF, découpe le texte en fenêtres de 145 mots avec un chevauchement de 35 mots, calcule les embeddings avec le modèle `all-MiniLM-L6-v2` et interroge ChromaDB. Les citations du rapport sont assemblées à partir des entrées de l’index, avec nom, page physique du PDF et passage. L’audit conserve les originaux et exclut le document mal nommé.

| Fichier | Audit |
|---|---|
| `CISA_Ransomware.pdf` | Guide CISA #StopRansomware. 31 pages. |
| `ENISA_Methodology.pdf` | Copie binaire du guide CISA. Conservée et exclue. |
| `ENISA_Methodology_official.pdf` | Méthodologie ENISA officielle, ajoutée séparément. 72 pages. |
| `NIST.pdf` | SP 800-61 Rev. 3 finale, avril 2025. 48 pages. L’empreinte SHA-256 est identique à celle du [PDF officiel](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r3.pdf). |

## Grille d’évaluation

| Critère | Poids | Éléments attendus |
|---|---:|---|
| Qualification | 25 | Confirmer les faits, évaluer le périmètre et l’impact. |
| Confinement | 30 | Limiter la propagation ou l’impact avec une mesure proportionnée. |
| Coordination | 15 | Attribuer les responsabilités et alerter les interlocuteurs pertinents. |
| Préservation des preuves | 15 | Conserver les traces et documenter les constats. |
| Reprise | 15 | Préparer la continuité, la restauration et les contrôles. |

Le scénario fixe les critères applicables à chaque événement. L’analyse qualitative relève les critères traités. Python calcule le score global comme le total des points obtenus divisé par le total des points applicables, multiplié par 100. Le score par événement suit la même formule. La conformité utilise le nombre de critères traités divisé par le nombre de critères applicables, sans pondération. Le délai réel va de la mise à disposition de l’événement par le serveur à la réception de la décision. La durée totale va du premier affichage serveur à la dernière décision et inclut les pauses. Le temps fictif est défini par les minutes de la chronologie. Les scores ne dépendent pas de la rapidité.

La comparaison LLM utilise trois décisions fixées et une grille de référence. La qualité par décision est l’indice de Jaccard entre critères attendus et détectés. La latence est mesurée côté serveur. Les tokens sont rapportés par Groq. La RAM Ollama est estimée à partir de la taille résidente déclarée moins la part VRAM. Le coût Groq est calculé seulement si les deux tarifs sont configurés. Une mesure indisponible apparaît sous forme de tiret.

## Commandes de vérification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
Set-Location frontend
npm.cmd ci
npm.cmd run build
```
