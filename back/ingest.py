import pdfplumber
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
from dotenv import load_dotenv
import os

from langgraph.graph import StateGraph, START, END
from typing import TypedDict, Optional

load_dotenv()


# Charger le PDF
def load_pdf(file_path: str, metadata: dict) -> list[Document]:
    """Extrait le texte d'un PDF page par page."""
    docs = []
    try:
        with pdfplumber.open(file_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text()
                if text and text.strip():  # ignore pages vides
                    docs.append(Document(
                        page_content=text,
                        metadata={
                            "source": metadata.get("filename", file_path),
                            "page": page_num + 1,
                            "categorie": metadata.get("categorie", "general"),
                            "circulaire_id": metadata.get("circulaire_id", "")
                        }
                    ))
    except Exception as e:
        print(f"Erreur d'extraction avec pdfplumber : {e}")
    return docs

# Chunking
def split_documents(docs: list[Document]) -> list:
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=512,
        chunk_overlap=50,
        add_start_index=True,
    )
    chunks = text_splitter.split_documents(docs)
    print(f"→ {len(docs)} pages découpées en {len(chunks)} chunks")
    return chunks

# Embedding + Stockage dans Qdrant
def get_vector_store() -> QdrantVectorStore:
    """Retourne le vector store Qdrant connecté."""
    #calcul des vecteurs d'embedding avec Ollama
    embeddings = OllamaEmbeddings(
        model="bge-m3",
        base_url=os.getenv("OLLAMA_URL", "http://localhost:11434")
    )

    # Connexion à Qdrant
    client = QdrantClient(url=os.getenv("QDRANT_URL"))
    collection = os.getenv("QDRANT_COLLECTION")

    # Crée la collection si elle n'existe pas
    if not client.collection_exists(collection):
        client.create_collection(
            collection_name=collection,
            vectors_config=VectorParams(size=1024, distance=Distance.COSINE)
        )

    #creation du vector store
    return QdrantVectorStore(
        client=client,
        collection_name=collection,
        embedding=embeddings,
    )



class IngestState(TypedDict):
    """État partagé entre les nœuds du graphe. Chaque nœud lit ce dont il a
    besoin dans le state et retourne un dict avec les clés qu'il met à jour
    (LangGraph fusionne automatiquement ce dict dans le state existant)."""
    file_path: str
    metadata: dict
    docs: list[Document]
    chunks: list
    nb_indexed: int


def node_load_pdf(state: IngestState) -> dict:
    """Nœud 1 : extraction du texte du PDF, page par page."""
    docs = load_pdf(state["file_path"], state["metadata"])
    return {"docs": docs}


def node_split_documents(state: IngestState) -> dict:
    """Nœud 2 : découpage des pages en chunks."""
    chunks = split_documents(state["docs"])
    return {"chunks": chunks}


def node_index_chunks(state: IngestState) -> dict:
    """Nœud 3 : calcul des embeddings et stockage dans Qdrant."""
    vector_store = get_vector_store()
    ids = vector_store.add_documents(documents=state["chunks"])
    print(f"{len(ids)} chunks indexés dans Qdrant")
    return {"nb_indexed": len(ids)}


def build_ingest_graph():
    """Construit le graphe d'ingestion : 3 nœuds enchaînés de façon linéaire,
    exactement dans le même ordre que l'ancien index_pdf()."""
    graph = StateGraph(IngestState)

    graph.add_node("load_pdf", node_load_pdf)
    graph.add_node("split_documents", node_split_documents)
    graph.add_node("index_chunks", node_index_chunks)

    # Enchaînement séquentiel, sans branchement (edges fixes, pas de condition)
    graph.add_edge(START, "load_pdf")
    graph.add_edge("load_pdf", "split_documents")
    graph.add_edge("split_documents", "index_chunks")
    graph.add_edge("index_chunks", END)

    return graph.compile()


# Instance globale du graphe compilé, créée une seule fois au chargement du module
ingest_graph = build_ingest_graph()


def index_pdf(file_path: str, metadata: dict) -> int:
    """Pipeline complet : PDF → chunks → embeddings → Qdrant.
    Invoque le graphe LangGraph au lieu d'enchaîner les fonctions directement,
    mais le résultat et le comportement restent identiques à l'original."""
    result = ingest_graph.invoke({
        "file_path": file_path,
        "metadata": metadata,
        "docs": [],
        "chunks": [],
        "nb_indexed": 0,
    })
    return result["nb_indexed"]