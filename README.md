# Assistant vocal d'éducation financière – zone CEMAC

Prototype d'agent conversationnel **vocal et bilingue (FR/EN)** fondé sur le RAG
(Retrieval-Augmented Generation) : il répond aux questions des ménages et des entreprises sur
leurs droits, l'ouverture de comptes, les services bancaires et les recours, **uniquement à
partir de documents officiels validés**, et cite ses sources.

```
 data/raw (fichiers validés) ─┐
 data/sources.yaml (URL BEAC/COBAC validées) ─┴─► make sync ─► index vectoriel (Chroma)
                                                                        │
 Micro ─► ASR (Whisper) ─► garde-fous ─► RAG (Chroma + LLM) ─► TTS (voix féminine) ─► Avatar
```

## Arborescence

```
app.py                 API FastAPI : /health, /chat, /voice, /tts, /ws/chat
src/
  config.py            paramètres (.env)
  guardrails.py        périmètre, données sensibles, avertissement
  memory.py            historique de session (en mémoire, borné, non persisté)
  rag/                 ingestion, embeddings, base vectorielle, prompts, LLM, pipeline
  voice/               ASR (faster-whisper) et TTS (edge-tts) avec minutage des mots
  rag/segments.py      segments de la base et orientation des questions
  rag/articles.py      reconstitution des articles à partir des extraits
  rag/lexical.py       recherche par mots ; rag/vocabulary.py : mots courants et termes juridiques
  rag/grounding.py     vérification de chaque phrase par un texte officiel
  rag/frequent.py      questions fréquentes (data/questions_frequentes.yaml)
  rag/web.py           collecte des documents en ligne (liste blanche d'URL)
  rag/sync.py          mise à jour incrémentale de l'index (empreintes SHA-256)
scripts/sync.py        synchronisation de l'index (make sync / make reindex)
scripts/lancer.py      mise à jour et démarrage en un double-clic (Lancer-assistante.bat)
scripts/partager.py    lien temporaire pour un testeur (Partager-assistante.bat)
scripts/evaluer_segments.py  mesure de la recherche avec et sans segmentation
data/raw/              documents locaux validés (non versionnés)
data/sources.yaml      liste blanche des URL officielles à indexer
tests/                 tests hors-ligne (aucun modèle ni clé API requis)
frontend/              React + Vite : avatar, micro, sous-titres, sources, FR/EN
```

## Démarrage rapide

```bash
# 1. Backend
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
make install                     # ou : pip install -r requirements.txt
cp .env.example .env             # puis choisir LLM_PROVIDER et sa clé

# 2. Base documentaire
#    déposer les PDF/MD/HTML validés dans data/raw/ et/ou déclarer des URL
#    dans data/sources.yaml, puis :
make sync

# 3. Lancer l'API (http://localhost:8000/docs)
make run

# 4. Frontend (http://localhost:5173), dans un autre terminal
make front
```

### Sous Windows : un double-clic

Une fois la première installation faite (ci-dessous), double-cliquer sur **`Lancer-assistante.bat`**
suffit. Il récupère la dernière version sur GitHub, installe les dépendances et réindexe les
documents seulement s'ils ont changé, démarre l'API et l'interface, puis ouvre le navigateur. Tant
que la fenêtre reste ouverte, une modification du code s'affiche toute seule. Pour ajouter des
documents : les déposer dans `data/raw/`, fermer la fenêtre, puis double-cliquer à nouveau.

Raccourci sur le Bureau : clic droit sur le fichier, *Envoyer vers*, *Bureau (créer un raccourci)*.

### Faire tester l'assistante à distance

Double-cliquer sur **`Partager-assistante.bat`**, puis saisir l'adresse e-mail de la personne. La
fenêtre affiche un lien et un message prêt à envoyer. Le lien fonctionne tant que la fenêtre reste
ouverte et que le PC est allumé ; il change à chaque lancement.

- **Accès.** Le lien passe par [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
  (gratuit, sans compte, prévu pour les tests). Le visiteur saisit son adresse et le code reçu par
  e-mail ; une adresse non autorisée n'entre pas.
- **Ce qui est visible.** L'interface, les questions et les documents cités (`src/partage.py`).
  L'administration (`/admin/sync`) et la documentation de l'API ne sont pas relayées.
- **Limites.** Les échanges passent par Cloudflare, et les questions s'affichent dans la fenêtre du PC.
  Le modèle local traite les questions l'une après l'autre. Certains réseaux de bureau bloquent
  ce type de lien : demander l'accord du service informatique avant de l'utiliser sur un PC ou un
  réseau professionnel.

### Sous Windows (sans `make`)

`make` n'existe pas par défaut sous Windows : lancez directement les commandes équivalentes.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python scripts/sync.py                 # = make sync
uvicorn app:app --reload --port 8000   # = make run
cd frontend; npm install; npm run dev  # = make front
```

La première synchronisation télécharge le modèle d'embeddings (`multilingual-e5-small`,
quelques centaines de Mo) depuis Hugging Face : il faut une connexion Internet, puis il reste
en cache. Pour tester sans téléchargement, mettez `EMBEDDING_PROVIDER=fake` dans `.env`.

Pour essayer sans clé ni modèle : `LLM_PROVIDER=fake`, `EMBEDDING_PROVIDER=fake`,
`ASR_PROVIDER=fake`, `TTS_PROVIDER=fake` (réponses extractives, pas de voix).

Tests : `make dev-install && make test`.

## Choix techniques et points ouverts

| Brique | Prototype (défaut) | Pistes |
|---|---|---|
| LLM | interchangeable : OpenAI, Anthropic, Ollama (local) | un modèle local via Ollama si les données ne doivent pas sortir |
| Embeddings | `intfloat/multilingual-e5-small` | e5-base/large selon les résultats d'évaluation |
| Base vectorielle | Chroma (fichiers locaux) | pgvector si hébergement BEAC |
| ASR | faster-whisper `small` | mesurer le WER sur des accents de la sous-région |
| TTS | edge-tts, voix configurables (`TTS_VOICE_FR`, `TTS_VOICE_EN`) | voir ci-dessous |
| Avatar | SVG 2D animé par l'énergie de la voix | 3D (Three.js) ou HeyGen / D-ID / Simli |

**Voix.** Les voix neuronales Microsoft proposent des voix anglaises d'Afrique (ex.
`en-NG-EzinneNeural`), mais à notre connaissance pas de voix française à accent d'Afrique
centrale : la voix FR par défaut est donc `fr-FR-DeniseNeural`. Pour une voix locale, envisager
une voix personnalisée (Azure Custom Neural Voice, ou clonage XTTS/F5-TTS) enregistrée avec
le **consentement écrit** d'une locutrice. Liste des voix : `edge-tts --list-voices`.

**Avatar.** Le nom, l'apparence et la voix de l'assistante sont à **faire valider par la
BEAC**. Le composant `frontend/src/components/Avatar.tsx` est conçu pour être remplacé.

## Sources documentaires et mises à jour

L'assistante ne répond **qu'à partir des documents indexés**. C'est voulu : la note de
cadrage demande des réponses fondées sur des documents institutionnels validés. Il y a deux
façons d'ajouter des documents.

1. **Fichiers locaux** : PDF, TXT, MD ou HTML déposés dans `data/raw/`.
2. **Documents en ligne** : URL de pages ou de PDF officiels déclarées dans
   `data/sources.yaml`. Avec `follow_pdfs: true`, les PDF liés depuis une page sont aussi
   indexés, s'ils sont sur un domaine autorisé. Il n'y a **pas de recherche web libre** :
   une URL hors de la liste est ignorée. Le lien s'affiche comme source dans l'interface.

### Segmentation de la base

Chaque document appartient à un segment, et l'assistante cherche d'abord dans celui de la question.

| Segment | Dossier dans `data/raw/` | Exemples |
|---|---|---|
| Assurance | `assurance/` | CIMA, CRCA |
| Banque et microfinance | `banque_microfinance/` | BEAC, COBAC, CIP, BIC, TEG, changes |
| Prévoyance sociale | `prevoyance_sociale/` | CIPRES |
| Marché financier | `marche_financier/` | BVMAC, COSUMAF, fonds d'investissement |
| Organismes de paiement | `organismes_paiement/` | établissements de paiement, GIMAC |

- **Classement.** Le dossier décide (à créer) ; les sous-dossiers sont libres, et des noms
  comme `SEGMENT ASSURANCE` ou `Marché financier` sont reconnus. Un fichier laissé en vrac est classé d'après son nom. Sinon il
  est « transversal » : consulté pour toutes les questions, dans la limite d'un quart des extraits et s'il est
  plus pertinent que ceux du segment.
  `make sync` affiche le résultat. Un fichier rangé dont une copie reste en vrac n'est indexé
  qu'une fois.
- **Orientation des questions.** Des mots-clés FR/EN (`src/rag/segments.py`) donnent un ou deux
  segments. Sans indice suffisant, la recherche porte sur toute la base. Une relance courte garde
  le segment précédent. L'API accepte aussi un champ `segment` pour l'imposer.
- **Onglets.** Dans l'interface, chaque onglet limite la recherche à son segment (et aux documents
  transversaux) et garde sa propre conversation. Si les mots de la question désignent un autre
  segment, un bouton propose de la reposer dans le bon onglet.
- **Mesure.** `python scripts/evaluer_segments.py` compare les extraits trouvés avec et sans
  segmentation, sur les questions de `data/evaluation_segments.yaml` (à compléter avec de vraies
  questions).

### Réponses vérifiables

- **Article entier.** Les extraits trouvés sont remplacés par l'article dont ils viennent
  (`src/rag/articles.py`), cité avec le nom du texte, son numéro et sa page. « Ouvrir le document »
  affiche le PDF à cette page.
- **Vérification.** Chaque phrase du modèle doit être confirmée par un article fourni
  (`src/rag/grounding.py`). Sinon sa réponse est remplacée par la citation du texte officiel, ou par
  « je n'ai pas trouvé ». Une réponse en anglais est vérifiée en français, puis traduite.
- **Questions fréquentes.** `data/questions_frequentes.yaml` désigne les articles qui répondent à une
  question, ou signale un sujet absent des documents. **À faire valider et compléter par un expert
  métier.**
- **Limite.** La vérification compare des mots : elle écarte beaucoup d'erreurs, pas toutes. Le texte
  cité reste la référence.

**Mises à jour.** `make sync` compare l'empreinte (SHA-256) de chaque fichier et de chaque
page avec celle de la dernière synchronisation (`data/chroma/manifest.json`), puis :

| Cas | Action |
|---|---|
| nouveau document | indexé |
| document modifié (fichier remplacé, page ou PDF changé en ligne) | nouvelle version indexée, **ancienne version supprimée** de l'index |
| document changé de segment | réindexé dans son nouveau segment |
| fichier supprimé de `data/raw/` ou URL retirée de `sources.yaml` | supprimé de l'index |
| document inchangé | rien (pas de recalcul) |

Si un site est inaccessible pendant la synchronisation, ses documents déjà indexés sont
conservés (une panne ne vide pas l'index), et l'erreur est signalée.

Une synchronisation interrompue (coupure, Ctrl + C) reprend où elle s'était arrêtée : relancer la
même commande. Sur un PC qui chauffe, `python scripts/sync.py --threads 2` ménage le processeur.

Un PDF scanné est une image : aucun texte n'en est extrait, et l'assistante ne peut pas s'en
servir. `make sync` signale ces fichiers ; il faut les remplacer par une version avec texte (OCR).

`make reindex` reconstruit tout l'index depuis zéro (après un changement de modèle
d'embeddings ou de taille de chunks, par exemple).

**Planification.** Trois options, au choix :

- **Dans l'API** : `SYNC_INTERVAL_HOURS=168` lance une synchronisation chaque semaine.
- **Endpoint d'administration** : définir `ADMIN_TOKEN`, puis appeler
  `curl -X POST -H "X-Admin-Token: $ADMIN_TOKEN" https://<api>/admin/sync`.
  Ça peut se faire depuis un cron Railway ou un serveur de la BEAC.
- **Cron système** (serveur Linux), par exemple chaque lundi à 3 h :
  `0 3 * * 1 cd /chemin/projet_BEAC && .venv/bin/python scripts/sync.py >> sync.log 2>&1`
  (sous Windows : Planificateur de tâches).

Sur Railway, monter un **volume** sur `data/` : sinon l'index est perdu à chaque déploiement.

## Garde-fous (note de cadrage, §10)

- réponses limitées aux documents indexés ; sous un seuil de pertinence (`RAG_MIN_SIMILARITY`),
  l'assistante dit qu'elle ne sait pas et oriente vers les services compétents ;
- recherche double, par le sens et par les mots exacts, avec les sigles développés
  (`src/rag/lexical.py`) ;
- contrôle de chaque réponse (`src/rag/grounding.py`) : si un nombre ou un sigle n'est pas dans les
  extraits, l'assistante cite le texte officiel au lieu de la réponse rédigée. Ce contrôle ne
  détecte pas une phrase fausse qui ne contient ni nombre ni sigle inventé ;
- refus des conseils d'investissement personnalisés ;
- refus et masquage des données sensibles (PIN, mot de passe, numéros de carte) dans les journaux ;
- historique en mémoire uniquement, limité à quelques échanges ;
- avertissement « information pédagogique, pas un conseil » affiché en permanence.

## Feuille de route

1. Cadrage technique ✅ (ce squelette)
2. Collecte et validation des documents avec le DIIF → `data/raw/` et `data/sources.yaml` ✅ (mécanisme de mise à jour en place)
3. Pipeline RAG : réglage du découpage, du `top_k` et du seuil
4. Couche vocale : choix et validation de la voix
5. API : ✅ endpoints de base ; ajouter authentification et limitation de débit
6. Frontend avatar : validation de l'identité visuelle
7. Canaux : WhatsApp (Cloud API), appel vocal et USSD (Africa's Talking, Twilio)
8. Évaluation : jeu de questions-réponses de référence, RAGAS, WER, latence, tests utilisateurs
9. Sécurité et conformité
10. Déploiement : Railway (`railway.toml`, `nixpacks.toml`, `Procfile`) ou Docker sur serveur BEAC

## Déploiement

- **Railway** : connecter le dépôt ; la configuration est lue dans `railway.toml`.
  Définir les variables de `.env.example` dans l'onglet *Variables*.
- **Docker** : `docker build -t assistant-cemac . && docker run -p 8000:8000 --env-file .env assistant-cemac`
- **Frontend** : `cd frontend && npm run build`, puis servir `frontend/dist/` en définissant
  `VITE_API_URL` avec l'URL de l'API.

Licence : à définir avec la BEAC.
