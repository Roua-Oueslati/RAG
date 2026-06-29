from fastapi import FastAPI, UploadFile, File, Form, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime
import shutil, os, uuid
from passlib.context import CryptContext

from database import get_db, init_db, Document, Conversation, ChatSession, Category, StatusEnum, User, RoleEnum, FeedbackEnum
from rag import ask
from ingest import index_pdf
from auth import get_current_user, create_access_token, verify_password, get_user_from_db

app = FastAPI(title="BankRAG API")

# ── Autoriser les requêtes depuis le frontend React (ports 5173 et 5174)
app.add_middleware(CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174"],
    allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"])

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── Initialisation de la base de données au démarrage
@app.on_event("startup")
def startup():
    init_db()

# ── Hashage des mots de passe avec bcrypt
pwd_context = CryptContext(schemes=["bcrypt"])

# ════════════════════════════════════════
#               AUTH
# ════════════════════════════════════════

class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str
    role: str = "USER"
    name: str = ""

@app.post("/auth/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    # Vérification unicité username et email
    existing = db.query(User).filter(User.username == req.username).first()
    if existing:
        raise HTTPException(400, "Nom d'utilisateur déjà pris")
    existing_email = db.query(User).filter(User.email == req.email).first()
    if existing_email:
        raise HTTPException(400, "Email déjà utilisé")
    # Création de l'utilisateur avec mot de passe hashé
    user = User(
        username=req.username,
        email=req.email,
        password=pwd_context.hash(req.password),
        role=RoleEnum.ADMIN if req.role == "ADMIN" else RoleEnum.USER,
        is_active=1
    )
    db.add(user)
    db.commit()
    return {"message": "Compte créé avec succès", "username": req.username}

class LoginRequest(BaseModel):
    username: str
    password: str

@app.post("/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    # Vérification des identifiants
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not pwd_context.verify(req.password, user.password):
        raise HTTPException(401, "Identifiants incorrects")
    if not user.is_active:
        raise HTTPException(403, "Compte désactivé")
    # Génération du token JWT
    token = create_access_token({
        "sub": user.username,
        "role": user.role.value,
        "id": user.id
    })
    return {
        "access_token": token,
        "role": user.role.value,
        "username": user.username
    }

# ════════════════════════════════════════
#            DOCUMENTS / CIRCULAIRES
# ════════════════════════════════════════

@app.post("/admin/upload")
async def upload_pdf(
    file: UploadFile = File(...),
    categorie: str = Form("general"),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403, "Accès refusé")

    # Sauvegarde physique du fichier
    file_id = str(uuid.uuid4())
    filename = f"{file_id}_{file.filename}"
    file_path = f"{UPLOAD_DIR}/{filename}"
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Enregistrement en BDD avec statut PENDING
    doc = Document(
        filename=filename,
        original_name=file.filename,
        categorie=categorie,
        status=StatusEnum.PENDING,
        uploaded_by=current_user["id"]
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # Indexation dans Qdrant (RAG)
    try:
        nb_chunks = index_pdf(file_path, {
            "filename": file.filename,
            "categorie": categorie,
            "circulaire_id": str(doc.id)
        })
        doc.status = StatusEnum.INDEXED
        doc.chunk_count = nb_chunks
        doc.indexed_at = datetime.utcnow()
        db.commit()
        return {"message": "Indexé", "chunks": nb_chunks, "doc_id": doc.id}
    except Exception as e:
        doc.status = StatusEnum.ERROR
        db.commit()
        raise HTTPException(500, f"Erreur indexation : {e}")

@app.get("/admin/documents")
def list_documents(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    docs = db.query(Document).order_by(Document.upload_date.desc()).all()
    return [{"id": d.id, "nom": d.original_name, "categorie": d.categorie,
             "statut": d.status, "chunks": d.chunk_count, "date": d.upload_date} for d in docs]

@app.delete("/admin/documents/{doc_id}")
def delete_document(doc_id: int, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc: raise HTTPException(404)
    db.delete(doc)
    db.commit()
    return {"message": "Supprimé"}

@app.get("/admin/documents/{doc_id}/file")
def serve_document_file(doc_id: int, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc: raise HTTPException(404, "Document introuvable")
    file_path = os.path.join(UPLOAD_DIR, doc.filename)
    if not os.path.exists(file_path):
        raise HTTPException(404, "Fichier introuvable sur le disque")
    return FileResponse(file_path, media_type="application/pdf", filename=doc.original_name)

# ════════════════════════════════════════
#               CATÉGORIES
# ════════════════════════════════════════

@app.get("/admin/categories")
def list_categories(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    categories = db.query(Category).all()
    return [{"id": c.id, "name": c.name} for c in categories]

class CategoryRequest(BaseModel):
    name: str

@app.post("/admin/categories")
def add_category(req: CategoryRequest, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    existing = db.query(Category).filter(Category.name == req.name).first()
    if existing:
        raise HTTPException(400, "Cette catégorie existe déjà")
    cat = Category(name=req.name)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "name": cat.name}

@app.delete("/admin/categories/{cat_id}")
def delete_category(cat_id: int, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(404, "Catégorie introuvable")
    db.delete(cat)
    db.commit()
    return {"message": "Catégorie supprimée"}

# ════════════════════════════════════════
#               PROFIL
# ════════════════════════════════════════

@app.get("/me")
def get_me(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == current_user["id"]).first()
    if not user:
        raise HTTPException(404, "Utilisateur introuvable")
    nb_convs = db.query(Conversation).filter(Conversation.user_id == user.id).count()
    return {
        "id":         user.id,
        "username":   user.username,
        "email":      user.email,
        "role":       user.role.value,
        "created_at": user.created_at,
        "is_active":  user.is_active,
        "nb_convs":   nb_convs,
    }

class UpdateProfileRequest(BaseModel):
    username: str
    email: str

@app.put("/me")
def update_me(req: UpdateProfileRequest, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == current_user["id"]).first()
    if not user:
        raise HTTPException(404, "Utilisateur introuvable")
    if req.username != user.username:
        existing = db.query(User).filter(User.username == req.username).first()
        if existing:
            raise HTTPException(400, "Ce nom d'utilisateur est déjà pris")
    if req.email != user.email:
        existing = db.query(User).filter(User.email == req.email).first()
        if existing:
            raise HTTPException(400, "Cet email est déjà utilisé")
    user.username = req.username.strip()
    user.email    = req.email.strip()
    db.commit()
    db.refresh(user)
    return {
        "id":       user.id,
        "username": user.username,
        "email":    user.email,
        "role":     user.role.value,
    }

class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str

@app.put("/me/password")
def change_password(req: ChangePasswordRequest, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == current_user["id"]).first()
    if not user:
        raise HTTPException(404)
    if not pwd_context.verify(req.old_password, user.password):
        raise HTTPException(400, "Mot de passe actuel incorrect")
    if len(req.new_password) < 6:
        raise HTTPException(400, "Le nouveau mot de passe doit comporter au moins 6 caractères")
    user.password = pwd_context.hash(req.new_password)
    db.commit()
    return {"message": "Mot de passe mis à jour avec succès"}

# ════════════════════════════════════════
#          QUESTION / RAG  ← MODIFIÉ ICI
# ════════════════════════════════════════

class QuestionRequest(BaseModel):
    question: str
    session_id: str | None = None

@app.post("/question")
def question(req: QuestionRequest, current_user=Depends(get_current_user), db: Session = Depends(get_db)):

    # ── Étape 1 : créer la session si elle n'existe pas encore
    session_id = req.session_id
    if not session_id:
        new_session = ChatSession(
            user_id=current_user["id"],
            title=req.question[:50] + ("..." if len(req.question) > 50 else "")
        )
        db.add(new_session)
        db.commit()
        db.refresh(new_session)
        session_id = new_session.id

    # ── Étape 2 : récupérer les 10 derniers échanges depuis la BDD
    #    → permet de reconstruire le contexte même après redémarrage du serveur
    #    → limite les tokens envoyés au modèle
    history = []
    if req.session_id:
        messages_db = db.query(Conversation)\
            .filter(Conversation.session_id == session_id)\
            .order_by(Conversation.timestamp.desc())\
            .limit(10)\
            .all()
        # Remettre dans l'ordre chronologique (le plus ancien en premier)
        messages_db = list(reversed(messages_db))
        history = [{"question": m.question, "reponse": m.reponse} for m in messages_db]

    # ── Étape 3 : appeler le RAG avec le thread_id et l'historique
    #    thread_id = session_id → LangGraph identifie la conversation
    #    history   = 10 derniers échanges → mémoire court-terme
    result = ask(req.question, thread_id=str(session_id), history=history)

    # ── Étape 4 : sauvegarder la nouvelle paire question/réponse en BDD
    conv = Conversation(
        session_id=session_id,
        user_id=current_user["id"],
        question=req.question,
        reponse=result["reponse"],
        sources=result["sources"]
    )
    db.add(conv)

    # Mettre à jour le timestamp de la session
    chat_session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if chat_session:
        chat_session.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(conv)

    return {**result, "conversation_id": conv.id, "session_id": session_id}

# ════════════════════════════════════════
#             HISTORIQUE
# ════════════════════════════════════════

@app.get("/conversations")
def get_history(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    # Retourne les 20 dernières sessions de l'utilisateur
    sessions = db.query(ChatSession)\
        .filter(ChatSession.user_id == current_user["id"])\
        .order_by(ChatSession.updated_at.desc()).limit(20).all()
    return [{"id": s.id, "question": s.title, "date": s.updated_at} for s in sessions]

@app.get("/conversations/{session_id}/messages")
def get_session_messages(session_id: str, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    # Vérifie que la session appartient à l'utilisateur connecté
    session = db.query(ChatSession).filter(ChatSession.id == session_id, ChatSession.user_id == current_user["id"]).first()
    if not session:
        raise HTTPException(404, "Session introuvable")
    messages = db.query(Conversation).filter(Conversation.session_id == session_id).order_by(Conversation.timestamp.asc()).all()
    return [{"id": m.id, "question": m.question, "reponse": m.reponse, "sources": m.sources, "date": m.timestamp} for m in messages]

@app.patch("/conversations/{conv_id}/feedback")
def feedback(conv_id: int, feedback: str, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conv_id, Conversation.user_id == current_user["id"]).first()
    if not conv: raise HTTPException(404)
    conv.feedback = feedback
    db.commit()
    return {"message": "Feedback enregistré"}

@app.delete("/conversations/{session_id}")
def delete_conversation(session_id: str, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    # Supprime la session (et en cascade ses messages si configuré en BDD)
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == current_user["id"]
    ).first()
    if not session:
        raise HTTPException(404, "Conversation introuvable")
    db.delete(session)
    db.commit()
    return {"message": "Conversation supprimée"}

# ════════════════════════════════════════
#             STATS ADMIN
# ════════════════════════════════════════

@app.get("/admin/stats")
def get_stats(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    total_docs  = db.query(Document).count()
    total_convs = db.query(Conversation).count()
    total_users = db.query(User).filter(User.role == RoleEnum.USER).count()
    indexed     = db.query(Document).filter(Document.status == StatusEnum.INDEXED).count()
    errors      = db.query(Document).filter(Document.status == StatusEnum.ERROR).count()
    users = db.query(User).filter(User.role == RoleEnum.USER).all()
    user_stats = []
    for u in users:
        nb_convs = db.query(Conversation).filter(Conversation.user_id == u.id).count()
        nb_pos   = db.query(Conversation).filter(
            Conversation.user_id == u.id,
            Conversation.feedback == FeedbackEnum.POSITIVE
        ).count()
        nb_neg   = db.query(Conversation).filter(
            Conversation.user_id == u.id,
            Conversation.feedback == FeedbackEnum.NEGATIVE
        ).count()
        last_conv = db.query(Conversation).filter(Conversation.user_id == u.id)\
            .order_by(Conversation.timestamp.desc()).first()
        user_stats.append({
            "id":            u.id,
            "username":      u.username,
            "email":         u.email,
            "is_active":     u.is_active,
            "created_at":    u.created_at,
            "nb_convs":      nb_convs,
            "nb_positive":   nb_pos,
            "nb_negative":   nb_neg,
            "last_activity": last_conv.timestamp if last_conv else None,
        })
    return {
        "documents":     total_docs,
        "indexed":       indexed,
        "errors":        errors,
        "conversations": total_convs,
        "users":         total_users,
        "user_stats":    user_stats,
    }

@app.get("/admin/users")
def get_users(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    users = db.query(User).all()
    return [{"id": u.id, "username": u.username, "email": u.email, "role": u.role, "is_active": u.is_active} for u in users]