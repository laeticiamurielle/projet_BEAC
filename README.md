# Assistant vocal d'éducation financière – zone CEMAC

Prototype d'agent conversationnel **vocal et bilingue (FR/EN)** fondé sur le RAG
(Retrieval-Augmented Generation) : il répond aux questions des ménages et des entreprises sur
leurs droits, l'ouverture de comptes, les services bancaires et les recours, **uniquement à
partir de documents officiels validés**, et cite ses sources.

```
 Micro ─► ASR (Whisper) ─► garde-fous ─► RAG (Chroma + LLM) ─► TTS (voix féminine) ─► Avatar
                                             │
                                  data/raw (textes BEAC/COBAC, guides, FAQ)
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
scripts/ingest.py      indexation des documents de data/raw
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
#    déposer les PDF/MD/HTML validés dans data/raw/, puis :
make ingest

# 3. Lancer l'API (http://localhost:8000/docs)
make run

# 4. Frontend (http://localhost:5173), dans un autre terminal
make front
```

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

## Garde-fous (note de cadrage, §10)

- réponses limitées aux documents indexés ; sous un seuil de pertinence (`RAG_MIN_SCORE`),
  l'assistante dit qu'elle ne sait pas et oriente vers les services compétents ;
- refus des conseils d'investissement personnalisés ;
- refus et masquage des données sensibles (PIN, mot de passe, numéros de carte) dans les journaux ;
- historique en mémoire uniquement, limité à quelques échanges ;
- avertissement « information pédagogique, pas un conseil » affiché en permanence.

## Feuille de route

1. Cadrage technique ✅ (ce squelette)
2. Collecte et validation des documents avec le DIIF → `data/raw/`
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
