
import pdfplumber
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams
from dotenv import load_dotenv
import os

load_dotenv()

# Charger le PDF 
# Chaque page du PDF est transformée en Document avec métadonnées (nom de fichier, numéro de page, catégorie, circulaire_id)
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

def index_pdf(file_path: str, metadata: dict) -> int:
    """Pipeline complet : PDF → chunks → embeddings → Qdrant."""
    docs   = load_pdf(file_path, metadata)
    chunks = split_documents(docs)
    vector_store = get_vector_store()
    ids = vector_store.add_documents(documents=chunks)
    print(f"{len(ids)} chunks indexés dans Qdrant")
    return len(ids)