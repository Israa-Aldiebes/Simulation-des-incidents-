# Exécuter CyberTabletop AI sous Windows

## Utiliser les vrais modèles avec SQLite

Exécutez les commandes suivantes dans PowerShell depuis le dossier du projet. Si l’environnement Python est absent, créez-le et installez les dépendances à l’aide de la section **Configuration complète**.

### 1. Vérifier la configuration sans afficher de secret

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad.exe .env
```

Dans l’éditeur, renseignez `GROQ_API_KEY`, puis vérifiez `GROQ_MODEL=openai/gpt-oss-20b`, `OLLAMA_MODEL=llama3.2:3b`, `OLLAMA_URL=http://127.0.0.1:11434` et `DATABASE_URL=sqlite:///runtime/llm.db` pour une base locale dédiée. Si vous avez déjà une base SQLite que vous voulez réutiliser, conservez son URL existante. Générez un secret JWT si le champ est vide, puis collez-le dans `JWT_SECRET`. La commande ci-dessous place le nouveau secret dans le presse-papiers sans l’afficher. Conservez le secret existant lors d’un changement de fournisseur.

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))" | Set-Clipboard
.\.venv\Scripts\python.exe -m cybertabletop.verify_llm --config
git check-ignore .env
```

Le diagnostic affiche seulement la présence des clés et les paramètres non sensibles. Réglez `LLM_MODE` sur `groq`, `ollama`, `auto` ou `demo` dans l’éditeur. Une variable PowerShell de même nom prévaut pour le terminal courant. Pour revenir à la configuration du fichier, utilisez `Remove-Item Env:LLM_MODE -ErrorAction SilentlyContinue`.

### 2. Tester le modèle GroqCloud

```powershell
.\.venv\Scripts\python.exe -m cybertabletop.verify_llm --provider groq
```

Un succès indique `json_valid: true` et `status: ok`. Le test effectue une petite requête authentifiée vers le modèle configuré.

### 3. Tester Ollama

Ouvrez Ollama. Si le serveur ne tourne pas, lancez `ollama serve` dans un terminal séparé.

```powershell
ollama pull llama3.2:3b
Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' | Select-Object -ExpandProperty models | Select-Object name
.\.venv\Scripts\python.exe -m cybertabletop.verify_llm --provider ollama
```

Si `ollama` est absent du PATH mais que le modèle figure dans la réponse de `/api/tags`, le test Python suffit.

### 4. Démarrer FastAPI et React

Dans le terminal FastAPI, arrêtez d’abord l’ancienne instance avec **Ctrl+C**. Appliquez la migration sur une base SQLite neuve avec la commande d’initialisation. Vous pouvez créer un compte Participant depuis la page de connexion. Le script d’initialisation propose aussi de créer un compte admin si nécessaire.

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
$env:LLM_MODE = 'groq'
.\.venv\Scripts\python.exe -m cybertabletop.init_db
New-Item -ItemType Directory -Path runtime -Force | Out-Null
.\.venv\Scripts\python.exe -m uvicorn cybertabletop.api:app --host 127.0.0.1 --port 8000 --log-level info 2>&1 | Tee-Object -FilePath runtime\fastapi-llm.log -Append
```

Si la base SQLite existante avait été créée par un démarrage sans Alembic et que l’initialisation signale que les tables existent déjà, vous pouvez démarrer FastAPI sur cette base pour le test ou choisir la base neuve `runtime/llm.db`. Chaque fichier de base conserve ses comptes et simulations.

Dans un second terminal

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI\frontend'
if (-not (Test-Path node_modules)) { npm.cmd ci }
npm.cmd run dev
```

### 5. Lancer un exercice Ransomware avec Groq

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/api/health'
Start-Process 'http://127.0.0.1:5173/'
```

Vérifiez que `mode` vaut `groq`. Connectez-vous avec un compte Participant ou créez-en un. Dans **Nouvel exercice**, choisissez **Ransomware**, **Santé**, **Intermédiaire** et **2 événements**. Soumettez votre décision à chaque étape puis téléchargez le PDF.

### 6. Vérifier les quatre agents

La simulation affiche le fournisseur du scénario, des observations, de chaque évaluation et du rapport. Le diagnostic suivant exécute les quatre agents avec le fournisseur imposé, reprend un checkpoint et confronte deux décisions sur le même événement initial.

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
.\.venv\Scripts\python.exe -m cybertabletop.verify_llm --provider groq --first-event
.\.venv\Scripts\python.exe -m cybertabletop.verify_llm --provider groq --exercise
Invoke-Item runtime\Verification_groq.pdf
```

Vérifiez les quatre entrées de `fournisseurs`, `conséquences_distinctes`, `événements_suivants_distincts`, le score calculé par Python et les références, lorsqu’elles sont disponibles. Les scénarios des deux fournisseurs sont générés indépendamment. Le test des deux décisions utilise le même scénario à l’intérieur de chaque exécution.

### 7. Comparer avec Ollama et vérifier le corpus

```powershell
.\.venv\Scripts\python.exe -m cybertabletop.verify_llm --provider ollama --exercise
Invoke-Item runtime\Verification_ollama.pdf
.\.venv\Scripts\python.exe -m cybertabletop.rag --audit
.\.venv\Scripts\python.exe -m cybertabletop.rag --query 'incident response risk management' --document NIST.pdf
.\.venv\Scripts\python.exe -m cybertabletop.rag --query 'ransomware response containment' --document CISA_Ransomware.pdf
.\.venv\Scripts\python.exe -m cybertabletop.rag --query 'tabletop exercise evaluation and lessons learned' --document ENISA_Methodology_official.pdf
```

Pour refaire le parcours dans l’interface, arrêtez FastAPI avec **Ctrl+C** et relancez l’étape 4 avec `$env:LLM_MODE = 'ollama'`. React peut rester ouvert. Les deux PDF de diagnostic indiquent les décisions, conséquences, scores et références utilisées. Les délais de réponse calculés dans ces PDF correspondent à des décisions envoyées par le script.

### 8. Observer et résoudre les erreurs

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
Get-Content runtime\fastapi-llm.log -Tail 25 -Wait
```

- `missing_key` ou `http_401` · Renseignez ou remplacez la clé Groq dans `.env`. Redémarrez FastAPI, puis relancez le test fournisseur.
- `http_429` · Attendez le rétablissement du quota ou vérifiez les limites de votre projet Groq.
- `http_404` · Vérifiez le nom du modèle et, pour Ollama, vérifiez `/api/tags` ou exécutez `ollama pull llama3.2:3b`.
- `connection` ou `timeout` · Vérifiez le service Ollama ou la connexion réseau. Pour une machine locale lente, augmentez `LLM_TIMEOUT` puis redémarrez FastAPI.
- `groq_invalid_generation` ou `groq_schema_rejected` · Groq a renvoyé HTTP 400 sur la génération ou sur `response_format`. Le schéma strict est essayé en premier avec GPT-OSS 20B. Si Groq le refuse, une seule tentative `json_object` sur le même modèle est autorisée et le résultat reste validé par Pydantic. Les logs indiquent le format de chaque tentative, le code fournisseur et `request_id` lorsqu’il est fourni.
- `invalid_json` ou `contract_rejected` · La sortie a échoué aux contraintes de validation. Une nouvelle tentative arrive automatiquement. Si elle échoue, l’interface affiche l’agent en cause. Rechargez la simulation si nécessaire et soumettez à nouveau la décision.
- Les modes `groq` et `ollama` utilisent exclusivement le fournisseur sélectionné. En `auto`, le routeur peut essayer l’autre fournisseur puis la démo, explicitement indiquée par l’interface et les logs. Le mode `demo` n’envoie aucun appel de génération à ces fournisseurs.

## Démo en deux terminaux

Le mode local détermine des résultats reproductibles sans clé API, PostgreSQL, Ollama et téléchargement d’un modèle. Les comptes de démonstration sont réservés à cette utilisation locale.

Terminal 1 · depuis PowerShell

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
$env:LLM_MODE = 'demo'
$env:DATABASE_URL = 'sqlite:///runtime/demo.db'
python --version
if (-not (Test-Path '.venv\Scripts\python.exe')) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m cybertabletop.init_db
.\.venv\Scripts\python.exe -m uvicorn cybertabletop.api:app --host 127.0.0.1 --port 8000
```

Terminal 2

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI\frontend'
npm.cmd ci
npm.cmd run dev
```

Ouvrez [l’application](http://127.0.0.1:5173/) et connectez-vous avec `participant` et `Demo-Cyber!2026`. Sélectionnez **Nouvel exercice**, choisissez 2 événements pour la première simulation et transmettez une décision par événement. Le PDF est disponible dans **Rapport post-mortem**. Les identifiants `encadrant` et `admin` utilisent le même mot de passe par défaut en démo. L’[API Swagger](http://127.0.0.1:8000/docs) permet aussi de tester les endpoints.

Les commandes de démo s’appliquent à un projet sans `.env` personnalisé ou avec `LLM_MODE=demo` et une base SQLite. Un mot de passe défini dans `ADMIN_PASSWORD` remplace le mot de passe par défaut pour les nouveaux comptes de démo.

## Configuration complète

### 1. Vérifier les prérequis

Ouvrez PowerShell dans le dossier du projet. Python 3.12 x64 est conseillé pour une nouvelle installation avec les dépendances d’embeddings. Le mode démo a également été exécuté avec Python 3.14. Utilisez Node 22.12+ ou 24.

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
python --version
py -0p
node --version
npm.cmd --version
git --version
Get-Command psql, ollama -ErrorAction SilentlyContinue
psql --version
ollama --version
```

Si PostgreSQL ou Ollama est absent, utilisez les installateurs [PostgreSQL pour Windows](https://www.postgresql.org/download/windows/) et [Ollama pour Windows](https://ollama.com/download/windows), puis ouvrez un nouveau terminal. Pour PostgreSQL, mémorisez le mot de passe du compte `postgres` défini dans l’installateur. L’installation du projet suppose un PostgreSQL joignable sur `127.0.0.1:5432`.

### 2. Créer l’environnement Python

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
if (-not (Test-Path '.venv\Scripts\python.exe')) { py -3.12 -m venv .venv }
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
. .\.venv\Scripts\Activate.ps1
python --version
python -m pip install -r requirements-rag.txt
```

Si un environnement existe déjà, son interpréteur est réutilisé. Pour le coeur de la démo sans embeddings, installez `requirements.txt` à la place de `requirements-rag.txt`. Le contournement de la politique d’exécution ne vaut que pour le terminal courant. On peut aussi lancer `.\.venv\Scripts\python.exe` explicitement.

### 3. Créer le rôle et la base PostgreSQL

Exécutez une seule fois avec un compte PostgreSQL qui a les privilèges de création. Les demandes de mot de passe de `psql` et `\password` masquent la saisie.

```powershell
psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE ROLE cybertabletop LOGIN;"
psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -c '\password cybertabletop'
psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE cybertabletop OWNER cybertabletop;"
```

### 4. Configurer les secrets et appliquer la migration

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
notepad.exe .env
```

Renseignez les valeurs suivantes et enregistrez. Remplacez les deux exemples entre chevrons. Si le mot de passe PostgreSQL contient des caractères réservés, encodez-les dans le segment mot de passe de l’URL. Le mode `auto` peut fonctionner avec un seul fournisseur ou utiliser la démo déterministe en dernier recours.

```dotenv
DATABASE_URL=postgresql+psycopg://cybertabletop:<mot_de_passe_encode>@127.0.0.1:5432/cybertabletop
JWT_SECRET=<valeur_longue_generee>
LLM_MODE=auto
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-20b
OLLAMA_MODEL=llama3.2:3b
OLLAMA_URL=http://127.0.0.1:11434
```

Saisissez votre clé Groq dans l’éditeur sur la ligne `GROQ_API_KEY`. Si vous disposez des tarifs applicables, indiquez `GROQ_INPUT_USD_PER_MILLION` et `GROQ_OUTPUT_USD_PER_MILLION`. Exécutez ensuite la migration et choisissez le mot de passe administrateur à l’invite. Les participants peuvent choisir **Créer un compte** depuis la connexion. Connectez-vous comme admin et ouvrez **Utilisateurs** pour créer les comptes Encadrant ou Administrateur.

```powershell
.\scripts\Init-Database.ps1
.\.venv\Scripts\python.exe -m alembic current
```

### 5. Télécharger et vérifier Ollama

Ouvrez l’application Ollama pour démarrer le service. Si elle ne tourne pas, lancez `ollama serve` dans un terminal distinct et laissez-le ouvert. Lancez ensuite ces commandes.

```powershell
ollama pull llama3.2:3b
ollama list
ollama run llama3.2:3b "Réponds uniquement avec le mot OK."
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

### 6. Auditer et indexer les PDF

Le dossier `data` contient le guide CISA original, le PDF NIST final et une copie officielle de la méthodologie ENISA ajoutée séparément. L’ancien `ENISA_Methodology.pdf` est identifié comme le guide CISA et laissé intact. Si la copie ENISA officielle manque dans un nouveau checkout, téléchargez [la version officielle](https://www.enisa.europa.eu/publications/the-enisa-cybersecurity-exercise-methodology) et enregistrez-la comme `data\ENISA_Methodology_official.pdf`.

```powershell
.\scripts\Init-Rag.ps1 -Audit
.\scripts\Init-Rag.ps1
```

Prévoyez un accès Internet au premier téléchargement de `sentence-transformers/all-MiniLM-L6-v2`. Le module signale les documents incorrects ou illisibles et indexe les passages du corpus valide. Pour une mise à jour, ajoutez le PDF admissible dans `data` et rejouez `Init-Rag.ps1`. Une nouvelle collection n’est rendue active qu’après la fin de l’indexation. L’index reste dans `runtime\chroma`.

### 7. Démarrer FastAPI

Terminal 1

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
.\.venv\Scripts\python.exe -m uvicorn cybertabletop.api:app --host 127.0.0.1 --port 8000
```

### 8. Installer et lancer React

Terminal 2

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI\frontend'
npm.cmd ci
npm.cmd run dev
```

### 9. Ouvrir l’application et Swagger

Depuis un troisième terminal

```powershell
Start-Process 'http://127.0.0.1:5173/'
Start-Process 'http://127.0.0.1:8000/docs'
Invoke-RestMethod 'http://127.0.0.1:8000/api/health'
```

### 10. Tester et produire un rapport

```powershell
Set-Location 'C:\Users\ISRAA\Desktop\CyberSim_AI'
.\.venv\Scripts\python.exe -m pytest -q
```

Avec le serveur lancé en démo locale et les identifiants par défaut, ce script exécute deux décisions et écrit un rapport.

```powershell
.\.venv\Scripts\python.exe scripts\demo_pdf.py
Invoke-Item runtime\Rapport_Demo.pdf
```

En mode complet, créez l’exercice avec un compte participant puis téléchargez le rapport depuis le navigateur. Pour comparer les vrais fournisseurs, ouvrez **Comparaison LLM** avec le compte admin ou encadrant en mode `auto`, après avoir configuré Ollama et Groq. Les mesures indisponibles sont indiquées comme telles.

### 11. Arrêter et redémarrer

Appuyez sur **Ctrl+C** dans les terminaux FastAPI et Vite. Si vous avez lancé `ollama serve` à la main, arrêtez-le de la même façon. Quittez Ollama via son icône si vous avez utilisé l’application. PostgreSQL peut continuer à tourner comme service Windows. Relancez les étapes 7 et 8 pour reprendre les simulations existantes. Avec le secret aléatoire de la démo, reconnectez-vous après le redémarrage.

### 12. Dépanner Windows

| Symptôme | Action |
|---|---|
| `psql` introuvable | Ajoutez le dossier `bin` de votre installation PostgreSQL au PATH de la session. Exemple `$env:Path += ';C:\Program Files\PostgreSQL\17\bin'` si la version installée est 17. |
| Connexion PostgreSQL refusée | Vérifiez le service dans `services.msc` et le port avec `Test-NetConnection 127.0.0.1 -Port 5432`. |
| Activation PowerShell bloquée | Utilisez `Set-ExecutionPolicy -Scope Process Bypass` ou appelez `.\.venv\Scripts\python.exe`. Pour npm, appelez `npm.cmd`. |
| `py -3.12` affiche « Accès refusé » | Vérifiez `Get-Command python`. Utilisez `python -m venv .venv` si ce binaire fonctionne. Pour une nouvelle installation Python 3.12, privilégiez l’installateur x64 de python.org. |
| Port 8000 ou 5173 occupé | Identifiez le processus avec `Get-NetTCPConnection -State Listen -LocalPort 8000,5173`. Arrêtez le service que vous avez lancé. Si vous changez le port API, adaptez aussi `frontend/vite.config.js`. |
| Besoin de relancer un service | Redémarrez FastAPI après modification de `.env`. Redémarrez aussi Vite après un changement de configuration du proxy. |
| Groq renvoie HTTP 401 ou 429 | Vérifiez la clé dans `.env` pour 401, puis le quota et les limites côté Groq pour 429. Vérifiez dans le rapport quel fournisseur a servi chaque étape. |
| Ollama renvoie 404 | Vérifiez le nom dans `ollama list` et téléchargez le modèle avant de relancer. |
| Erreur d’installation RAG | Vérifiez la version Python et l’accès à PyPI. Si PyTorch ou Chroma ne fournit pas de roue compatible, utilisez un environnement Python 3.12 x64 indépendant. |
| Téléchargement du modèle indisponible | Vérifiez l’accès à Hugging Face puis relancez l’indexation. Le mode démo reste disponible avec le corpus déjà indexé ou sans sources documentaires. |
| PDF illisible ou mauvais document | Exécutez `Init-Rag.ps1 -Audit` et consultez les statuts. Un PDF scanné sans couche texte requiert une copie avec texte ou OCR avant ingestion. |
