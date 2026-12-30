# BankRAG — Assistant RAG sur les circulaires bancaires

Application **RAG (Retrieval-Augmented Generation)** qui permet d'interroger en langage naturel des circulaires bancaires (PDF en français/arabe). Le système indexe les documents dans une base vectorielle, récupère les passages pertinents, puis génère une réponse sourcée avec un LLM — en tenant compte des versions de circulaires (remplacement, expiration, modification d'articles).

## Fonctionnalités

- **Authentification** : inscription / connexion (JWT), rôles `ADMIN` et `USER`, profil.
- **Ingestion de circulaires (admin)** : upload de PDF, extraction de texte (pdfplumber pour le français, OCR Tesseract pour l'arabe), découpage en chunks, indexation dans **Qdrant**.
- **Gestion du cycle de vie documentaire** : détection du numéro de référence, de la langue, du remplacement d'une circulaire, des modifications d'articles ; statut de validité (en vigueur / expirée) propagé aux chunks Qdrant.
- **Chat RAG** : question → recherche de similarité → enrichissement du contexte (annotations « expirée / remplacée / nouvelle version ») → réponse générée par **Groq** (Llama/Qwen) avec historique de conversation (mémoire par session).
- **Sources & traçabilité** : chaque réponse s'appuie sur les chunks récupérés (circulaire, page, extrait).
- **Historique** : sessions de chat par utilisateur, consultation et suppression.
- **Cache** : mise en cache Redis des réponses/recherches pour accélérer les requêtes répétées.
- **Évaluation** : script d'évaluation RAG (RAGAS) et jeu de données de test (`back/evaluate_rag.py`, `back/ragas_dataset.py`).

## Stack technique

| Couche | Technologies |
|---|---|
| Backend | Python, FastAPI, LangChain / LangGraph, SQLAlchemy |
| LLM & embeddings | Groq (génération), Ollama (embeddings), Qdrant (vector store) |
| Données | PostgreSQL (utilisateurs, documents, conversations), Redis (cache) |
| Frontend | React 19, Vite, React Query, Axios, Tailwind CSS |
| Infra locale | Docker Compose (Qdrant, PostgreSQL, Redis) |

## Architecture (vue simple)

1. L'admin uploade un PDF → `back/ingest.py` extrait le texte, détecte la langue/référence, découpe et indexe les chunks dans Qdrant.
2. L'utilisateur pose une question → `back/rag.py` récupère les chunks pertinents, enrichit le contexte avec les règles de validité/remplacement, puis interroge le modèle Groq.
3. La conversation et les métadonnées sont stockées dans PostgreSQL ; le cache Redis réduit les appels redondants.

## Prérequis

- Python 3.11+
- Node.js 20+
- Docker & Docker Compose
- [Ollama](https://ollama.com/) en local (pour les embeddings)
- Une clé API [Groq](https://console.groq.com/)

## Démarrage rapide

### 1) Lancer les services (Qdrant, PostgreSQL, Redis)

```bash
docker compose up -d
```

Services exposés : Qdrant `http://localhost:6334`, PostgreSQL `localhost:5432` (`rag` / `rag123` / `rag_db`), Redis `localhost:6379`.

### 2) Configurer le backend

```bash
cd back
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt   # ou installez les dépendances listées dans le projet
cp ../.env.example ../.env        # puis renseignez GROQ_API_KEY, SECRET_KEY, etc.
```

> Le backend charge les variables depuis le fichier `.env` à la racine (voir `.env.example`).

Lancez l'API :

```bash
uvicorn main:app --reload --port 8000
```

API : `http://localhost:8000` (documentation Swagger : `http://localhost:8000/docs`).

### 3) Lancer le frontend

```bash
cd front
npm install
npm run dev
```

Frontend : `http://localhost:5173`.

## Variables d'environnement

Voir [`.env.example`](.env.example) :

- `GROQ_API_KEY` / `GROQ_MODEL` — modèle de génération Groq.
- `QDRANT_URL` / `QDRANT_COLLECTION` — base vectorielle.
- `OLLAMA_URL` — service d'embeddings local.
- `DATABASE_URL` — connexion PostgreSQL.
- `REDIS_URL` — cache.
- `SECRET_KEY` — signature JWT.

## Structure du projet

```
RAG/
├── back/
│   ├── main.py            # API FastAPI (auth, upload, chat, historique, admin)
│   ├── rag.py             # pipeline RAG (retrieval, enrichissement, génération)
│   ├── ingest.py          # ingestion PDF, OCR, découpage, indexation Qdrant
│   ├── database.py        # modèles SQLAlchemy / PostgreSQL
│   ├── auth.py            # JWT / authentification
│   ├── cache.py           # cache Redis
│   ├── evaluate_rag.py    # évaluation RAGAS
│   └── ragas_dataset.py   # jeu de données d'évaluation
├── front/                 # application React (Vite)
│   └── src/pages/         # Login, Dashboard, Upload, Documents, Chat, Historique, Profil
├── docker-compose.yml     # Qdrant + PostgreSQL + Redis
├── .env.example
└── README.md
```

## Évaluation

```bash
cd back
python evaluate_rag.py
```

Le script s'appuie sur `ragas_dataset.py` et produit des métriques (fidélité, pertinence, rappel/précision de contexte).

## Notes

- Les PDF uploadés sont stockés localement dans `back/uploads/` (ignoré par Git) et leurs métadonnées en base.
- Les volumes Docker (`pg_data/`, `qdrant_data/`) sont locaux et ignorés par Git.
- Ne commitez jamais votre `.env` (clés API / secrets).
