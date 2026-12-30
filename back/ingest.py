import os
import re
import numpy as np
import pdfplumber
import pytesseract
from pdf2image import convert_from_path
from typing import TypedDict, Optional

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, Filter, FieldCondition, MatchValue

from langgraph.graph import StateGraph, START, END
from dotenv import load_dotenv

load_dotenv()

def detecter_langue(file_path: str) -> str:
    """Retourne 'ar' ou 'fr' selon la langue dominante de la 1ere page.
    Utilité : toute la suite du pipeline (OCR vs pdfplumber, patterns regex
    FR vs AR) dépend de ce choix initial."""
    try:
        with pdfplumber.open(file_path) as pdf:
            texte = pdf.pages[0].extract_text() or ""
    except Exception as e:
        print(f"Erreur detection langue : {e}")
        return "fr"

    nb_arabe = len(re.findall(r'[\u0600-\u06FF]', texte))
    nb_latin = len(re.findall(r'[A-Za-zÀ-ÿ]', texte))
    return "ar" if nb_arabe > nb_latin else "fr"


# Extraction de texte (OCR pour l'arabe, pdfplumber pour le français)

def ocr_premiere_page(file_path: str) -> str:
    """OCR de la 1ere page uniquement (en-tête = référence de la circulaire).
    Utile car les PDF arabes ont des chiffres corrompus dans le texte encodé,
    donc pdfplumber seul est peu fiable pour cette langue."""
    try:
        pages = convert_from_path(file_path, dpi=300, first_page=1, last_page=1)
        return pytesseract.image_to_string(pages[0], lang="ara", config="--psm 6")
    except Exception as e:
        print(f"Erreur OCR (premiere page) : {e}")
        return ""


def ocr_document_complet(file_path: str, max_pages: int = 15) -> str:
    """OCR de toutes les pages (arabe). Limité à max_pages pour éviter un
    coût OCR excessif sur de très longs documents."""
    try:
        pages = convert_from_path(file_path, dpi=300, first_page=1, last_page=max_pages)
        textes = [pytesseract.image_to_string(p, lang="ara", config="--psm 6") for p in pages]
        return "\n".join(textes)
    except Exception as e:
        print(f"Erreur OCR (document complet) : {e}")
        return ""


def texte_pdfplumber_premiere_page(file_path: str) -> str:
    """Texte de la 1ere page via pdfplumber (français, fiable et rapide)."""
    try:
        with pdfplumber.open(file_path) as pdf:
            return pdf.pages[0].extract_text() or ""
    except Exception as e:
        print(f"Erreur extraction pdfplumber (1ere page) : {e}")
        return ""


def texte_pdfplumber_complet(file_path: str, max_pages: int = 30) -> str:
    """Texte complet via pdfplumber (français)."""
    try:
        with pdfplumber.open(file_path) as pdf:
            pages = pdf.pages[:max_pages]
            return "\n".join((p.extract_text() or "") for p in pages)
    except Exception as e:
        print(f"Erreur extraction pdfplumber (complet) : {e}")
        return ""


def extraire_texte_pour_similarite(file_path: str, langue: str) -> str:
    """Retourne le texte complet (OCR si arabe, pdfplumber si français),
    servant de base au calcul d'embedding pour la similarité sémantique."""
    if langue == "ar":
        return ocr_document_complet(file_path)
    return texte_pdfplumber_complet(file_path)


# Patterns regex : détection de remplacement / abrogation

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200
PATTERN_NUMERO_CIRCULAIRE_AR = r"(\d{1,4})\s*لسنة\s*(\d{4})"

PATTERNS_REMPLACEMENT_EXPLICITE_AR = [
    r"يلغي\s+(?:أحكام\s+)?[مه]نشور\s*(?:عدد)?\s*(\d{1,4})\s*لسنة\s*(\d{4})",
    r"تلغى\s+(?:أحكام\s+)?[مه]نشور\s*(?:عدد)?\s*(\d{1,4})\s*لسنة\s*(\d{4})",
    r"يعوض\s+(?:أحكام\s+)?[مه]نشور\s*(?:عدد)?\s*(\d{1,4})\s*لسنة\s*(\d{4})",
    r"نسخ\s+(?:أحكام\s+)?[مه]نشور\s*(?:عدد)?\s*(\d{1,4})\s*لسنة\s*(\d{4})",
    r"تنقيح\s+و\s*إتمام\s+[مه]نشور\s*(?:عدد)?\s*(\d{1,4})\s*لسنة\s*(\d{4})",
]

PATTERNS_ABROGATION_GENERIQUE_AR = [
    r"تلغى\s+الأحكام\s+المخالفة",
    r"تلغى\s+جميع\s+الأحكام\s+السابقة",
    r"وتبقى\s+بقية\s+الأحكام",
]

PATTERN_NUMERO_CIRCULAIRE_FR = r"circulaire[\s\S]{0,80}?n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})"

PATTERNS_REMPLACEMENT_EXPLICITE_FR = [
    r"abroge\s+(?:la\s+)?circulaire\s+n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})",
    r"annule\s+et\s+remplace\s+(?:la\s+)?circulaire\s+n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})",
    r"modifiant\s+(?:la\s+)?circulaire\s+n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})",
    r"(?:vient\s+se\s+substituer|se\s+substitue)\s+à\s+(?:la\s+)?circulaire\s+n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})",
    r"en\s+remplacement\s+de\s+(?:la\s+)?circulaire\s+n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})",
]

PATTERNS_ABROGATION_GENERIQUE_FR = [
    r"(?:sont\s+abrogées|abrogées)\s+(?:toutes\s+)?(?:les\s+)?dispositions\s+contraires",
    r"abroge\s+toute\s+disposition\s+antérieure\s+contraire",
    r"nonobstant\s+toute\s+disposition\s+contraire",
]

PATTERNS_MODIFICATION_PARTIELLE_FR = [
    r"l['’]article\s+(\d+)\s+de\s+la\s+circulaire\s+n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})\s+est\s+modifi",
    r"complète\s+l['’]article\s+(\d+)\s+de\s+la\s+circulaire\s+n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})",
    r"modifiant\s+l['’]article\s+(\d+)\s+de\s+la\s+circulaire\s+n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})",
    r"abrog[ée]{1,2}s?[\s\S]{0,150}?dispositions\s+de\s+l['’]article\s+(\d+)\s+de\s+la\s+circulaire[\s\S]{0,80}?n\s*[°oO]\s*([\d]{1,4}[\-/][\d]{2,4})",
]

PATTERNS_MODIFICATION_PARTIELLE_AR = [
    r"يتم\s+تنقيح\s+الفصل\s+(\S+)\s+من\s+[مه]نشور\s*(?:عدد)?\s*(\d{1,4})\s*لسنة\s*(\d{4})",
    r"ينقح\s+الفصل\s+(\S+)\s+من\s+[مه]نشور\s*(?:عدد)?\s*(\d{1,4})\s*لسنة\s*(\d{4})",
]


def normaliser_reference(brut: str) -> str:
    """Normalise une référence (FR ou AR) au format unique 'NUMERO/ANNEE',
    pour que les références des deux langues soient comparables telles
    quelles dans la base de données."""
    brut = brut.replace("-", "/")
    parties = brut.split("/")
    if len(parties) != 2:
        return brut
    a, b = parties
    if len(a) == 4:
        annee, numero = a, b
    else:
        numero, annee = a, b
    return f"{numero}/{annee}"


def extraire_numero_reference(file_path: str) -> Optional[str]:
    """Extrait le numéro de référence DE la circulaire elle-même (pas celle
    qu'elle remplace). OCR pour l'arabe (chiffres corrompus en texte natif),
    pdfplumber pour le français (fiable et plus rapide)."""
    langue = detecter_langue(file_path)

    if langue == "ar":
        texte = ocr_premiere_page(file_path)
        if not texte:
            return None
        entete = texte.split("الموضوع")[0]
        match = re.search(PATTERN_NUMERO_CIRCULAIRE_AR, entete)
        if match:
            return normaliser_reference(f"{match.group(1)}-{match.group(2)}")
        return None

    texte = texte_pdfplumber_premiere_page(file_path)
    if not texte:
        return None

    borne = len(texte)
    for mot in (r"\bVu\b", r"\bObjet\b"):
        m = re.search(mot, texte, re.IGNORECASE)
        if m:
            borne = min(borne, m.start())
    entete = texte[:borne]

    match = re.search(PATTERN_NUMERO_CIRCULAIRE_FR, entete, re.IGNORECASE)
    if match:
        return normaliser_reference(match.group(1))
    return None


def detecter_remplacement(file_path: str) -> dict:
    """CAS 1 (explicite) + CAS 2 (générique) : analyse le document et
    retourne {"ref_remplacee": ... ou None, "a_verifier": bool}.
    Zéro appel LLM : uniquement des regex, exécutées une seule fois à
    l'ingestion."""
    resultat = {"ref_remplacee": None, "a_verifier": False}
    langue = detecter_langue(file_path)

    if langue == "ar":
        texte = ocr_document_complet(file_path)
        patterns_explicite = PATTERNS_REMPLACEMENT_EXPLICITE_AR
        patterns_generique = PATTERNS_ABROGATION_GENERIQUE_AR
        format_ref = lambda m: f"{m.group(1)}-{m.group(2)}"
        flags = 0
    else:
        texte = texte_pdfplumber_complet(file_path)
        patterns_explicite = PATTERNS_REMPLACEMENT_EXPLICITE_FR
        patterns_generique = PATTERNS_ABROGATION_GENERIQUE_FR
        format_ref = lambda m: m.group(1)
        flags = re.IGNORECASE

    if not texte:
        return resultat

    for pattern in patterns_explicite:
        match = re.search(pattern, texte, flags)
        if match:
            resultat["ref_remplacee"] = normaliser_reference(format_ref(match))
            return resultat

    for pattern in patterns_generique:
        if re.search(pattern, texte, flags):
            resultat["a_verifier"] = True
            return resultat

    return resultat


def detecter_modification_partielle(file_path: str) -> Optional[dict]:
    """Cherche si le document ne remplace qu'UN SEUL ARTICLE d'une circulaire
    existante (pas le document entier). Retourne
    {"numero_article": "5", "ref_circulaire": "45/2018"} ou None."""
    langue = detecter_langue(file_path)

    if langue == "ar":
        texte = ocr_document_complet(file_path)
        for pattern in PATTERNS_MODIFICATION_PARTIELLE_AR:
            match = re.search(pattern, texte)
            if match:
                numero_article, numero, annee = match.group(1), match.group(2), match.group(3)
                return {
                    "numero_article": numero_article,
                    "ref_circulaire": normaliser_reference(f"{numero}-{annee}"),
                }
        return None

    texte = texte_pdfplumber_complet(file_path)
    for pattern in PATTERNS_MODIFICATION_PARTIELLE_FR:
        match = re.search(pattern, texte, re.IGNORECASE)
        if match:
            numero_article, ref_brute = match.group(1), match.group(2)
            return {
                "numero_article": numero_article,
                "ref_circulaire": normaliser_reference(ref_brute),
            }
    return None


# remplacement implicite par similarité sémantique (embeddings)

def cosine_similarity(a, b) -> float:
    """Similarité cosinus entre deux vecteurs (numpy)."""
    a, b = np.asarray(a), np.asarray(b)
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


def _embedding_moyen_document(circulaire_id: str) -> Optional[np.ndarray]:
    """Récupère tous les vecteurs déjà indexés dans Qdrant pour une
    circulaire donnée et retourne leur moyenne (mean pooling) : une
    approximation simple du 'sens global' du document, sans recalculer
    d'embedding (zéro appel au modèle)."""
    client = QdrantClient(url=os.getenv("QDRANT_URL"))
    collection = os.getenv("QDRANT_COLLECTION")

    points, _ = client.scroll(
        collection_name=collection,
        scroll_filter=Filter(
            must=[FieldCondition(key="metadata.circulaire_id", match=MatchValue(value=str(circulaire_id)))]
        ),
        with_vectors=True,
        limit=200,
    )
    if not points:
        return None
    vecteurs = [p.vector for p in points if p.vector is not None]
    if not vecteurs:
        return None
    return np.mean(np.array(vecteurs), axis=0)


def detecter_candidat_semantique(circulaire_id: str, categorie: str, db_session, seuil: float = 0.85) -> dict:
    """CAS 3 : compare le nouveau document (déjà indexé dans Qdrant) à
    toutes les circulaires ACTIVES de la même catégorie. Retourne
    {"candidat_id": <int> ou None, "score": <float>}.
    Ne crée jamais de lien automatique : sert uniquement à alimenter la
    file de vérification manuelle admin (a_verifier). Zéro appel LLM
    génératif -- uniquement des embeddings déjà calculés + cosinus."""
    from database import Document, ValiditeEnum  # import local, évite une dépendance circulaire

    resultat = {"candidat_id": None, "score": 0.0}

    embedding_nouveau = _embedding_moyen_document(circulaire_id)
    if embedding_nouveau is None:
        return resultat

    candidats = db_session.query(Document).filter(
        Document.categorie == categorie,
        Document.statut_validite == ValiditeEnum.ACTIF,
        Document.id != int(circulaire_id),
    ).all()

    meilleur_score = 0.0
    meilleur_id = None

    for doc in candidats:
        embedding_existant = _embedding_moyen_document(str(doc.id))
        if embedding_existant is None:
            continue
        score = cosine_similarity(embedding_nouveau, embedding_existant)
        if score > meilleur_score:
            meilleur_score = score
            meilleur_id = doc.id

    if meilleur_id is not None and meilleur_score >= seuil:
        resultat["candidat_id"] = meilleur_id
        resultat["score"] = meilleur_score
    else:
        resultat["score"] = meilleur_score

    return resultat


def load_pdf(file_path: str, metadata: dict) -> list:
    """Extrait le texte d'un PDF page par page (pdfplumber suffit pour le
    chunking/embeddings, arabe ou français)."""
    docs = []
    try:
        with pdfplumber.open(file_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text()
                if text and text.strip():
                    docs.append(Document(
                        page_content=text,
                        metadata={
                            "source": metadata.get("filename", file_path),
                            "page": page_num + 1,
                            "categorie": metadata.get("categorie", "general"),
                            "circulaire_id": metadata.get("circulaire_id", ""),
                            "reference": metadata.get("numero_reference", ""),
                            "statut_validite": metadata.get("statut_validite", "actif"),
                            "langue": metadata.get("langue", ""),
                        }
                    ))
    except Exception as e:
        print(f"Erreur d'extraction avec pdfplumber : {e}")
    return docs


def split_documents(docs: list) -> list:
    """Découpe les pages en chunks de 512 caractères avec 50 de chevauchement
    (chevauchement = évite de couper une phrase importante pile à la
    frontière entre deux chunks)."""
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1024,
        chunk_overlap=200,
        add_start_index=True,
    )
    chunks = text_splitter.split_documents(docs)
    print(f"→ {len(docs)} pages decoupees en {len(chunks)} chunks")
    return chunks


def get_vector_store() -> QdrantVectorStore:
    """Retourne le vector store Qdrant connecté. Le modèle d'embedding est
    multilingue (FR/AR/EN), donc un seul index peut contenir des chunks des
    deux langues mélangés."""
    embeddings = OllamaEmbeddings(
        model="bge-m3",
        base_url=os.getenv("OLLAMA_URL", "http://localhost:11434")
    )

    client = QdrantClient(url=os.getenv("QDRANT_URL"))
    collection = os.getenv("QDRANT_COLLECTION")

    if not client.collection_exists(collection):
        client.create_collection(
            collection_name=collection,
            vectors_config=VectorParams(size=1024, distance=Distance.COSINE)  
        )

    return QdrantVectorStore(
        client=client,
        collection_name=collection,
        embedding=embeddings,
    )


class IngestState(TypedDict):
    file_path: str
    metadata: dict
    docs: list
    chunks: list
    nb_indexed: int


def node_load_pdf(state: IngestState) -> dict:
    return {"docs": load_pdf(state["file_path"], state["metadata"])}


def node_split_documents(state: IngestState) -> dict:
    return {"chunks": split_documents(state["docs"])}


def node_index_chunks(state: IngestState) -> dict:
    vector_store = get_vector_store()
    ids = vector_store.add_documents(documents=state["chunks"])
    print(f"{len(ids)} chunks indexes dans Qdrant")
    return {"nb_indexed": len(ids)}


def build_ingest_graph():
    """Graphe LangGraph à 3 étapes : charger → découper → indexer.
    Utilité de LangGraph ici : rend le pipeline explicite et traçable
    (chaque étape est un nœud), plus facile à étendre plus tard (ex.
    ajouter un nœud de détection de remplacement)."""
    graph = StateGraph(IngestState)

    graph.add_node("load_pdf", node_load_pdf)
    graph.add_node("split_documents", node_split_documents)
    graph.add_node("index_chunks", node_index_chunks)

    graph.add_edge(START, "load_pdf")
    graph.add_edge("load_pdf", "split_documents")
    graph.add_edge("split_documents", "index_chunks")
    graph.add_edge("index_chunks", END)

    return graph.compile()


ingest_graph = build_ingest_graph()


def index_pdf(file_path: str, metadata: dict) -> int:
    """Point d'entrée du pipeline complet : PDF -> chunks -> embeddings -> Qdrant."""
    result = ingest_graph.invoke({
        "file_path": file_path,
        "metadata": metadata,
        "docs": [],
        "chunks": [],
        "nb_indexed": 0,
    })
    return result["nb_indexed"]

# mettre à jour les chunks en expirés en cas d'expiration d'un circulaire
def mettre_a_jour_statut_qdrant(circulaire_id, nouveau_statut: str):
    """Met à jour le champ statut_validite dans TOUS les chunks Qdrant déjà
    indexés pour une circulaire donnée (ex. passer de 'actif' à 'abroge').
    Simple update de payload : zéro token, zéro appel LLM."""
    client = QdrantClient(url=os.getenv("QDRANT_URL"))
    collection = os.getenv("QDRANT_COLLECTION")

    client.set_payload(
        collection_name=collection,
        payload={"metadata.statut_validite": nouveau_statut},
        points_selector=Filter(
            must=[FieldCondition(key="metadata.circulaire_id", match=MatchValue(value=str(circulaire_id)))]
        ),
    )


def supprimer_chunks_qdrant(circulaire_id):
    """NOUVEAU : supprime définitivement tous les chunks Qdrant d'une
    circulaire donnée. Utilisé par DELETE /admin/documents/{doc_id} --
    avant ce correctif, supprimer un document en base laissait ses vecteurs
    orphelins dans Qdrant, qui pouvaient continuer à ressortir dans les
    réponses du RAG alors même que le document n'existait plus."""
    client = QdrantClient(url=os.getenv("QDRANT_URL"))
    collection = os.getenv("QDRANT_COLLECTION")

    client.delete(
        collection_name=collection,
        points_selector=Filter(
            must=[FieldCondition(key="metadata.circulaire_id", match=MatchValue(value=str(circulaire_id)))]
        ),
    )