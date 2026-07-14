from fastapi import FastAPI, UploadFile, File, Form, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime
import shutil, os, uuid
from passlib.context import CryptContext

from database import get_db, init_db, Document, Conversation, ChatSession, Category, StatusEnum, User, RoleEnum, FeedbackEnum, ValiditeEnum, ModificationArticle
from rag import ask
from ingest import index_pdf, extraire_numero_reference, detecter_remplacement, detecter_langue, detecter_candidat_semantique, detecter_modification_partielle, mettre_a_jour_statut_qdrant, supprimer_chunks_qdrant
from auth import get_current_user, create_access_token, verify_password, get_user_from_db
# ── NOUVEAU : cache Redis
from cache import cache_get, cache_set, cache_invalidate_namespace

app = FastAPI(title="BankRAG API")


app.add_middleware(CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"])

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── Initialisation de la base de données au démarrage
@app.on_event("startup")
def startup():
    init_db()

pwd_context = CryptContext(schemes=["bcrypt"])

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


@app.post("/admin/upload")
async def upload_pdf(
    file: UploadFile = File(...),
    categorie: str = Form("general"),
    remplace_reference_manuelle: str = Form(""),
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

    langue = detecter_langue(file_path)
    numero_reference = extraire_numero_reference(file_path)

    doc = Document(
        filename=filename,
        original_name=file.filename,
        categorie=categorie,
        numero_reference=numero_reference,
        statut_validite=ValiditeEnum.ACTIF,
        langue=langue,
        status=StatusEnum.PENDING,
        uploaded_by=current_user["id"]
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    # détection d'une modification partielle (un seul article)
    modif_partielle = detecter_modification_partielle(file_path)
    modif_partielle_enregistree = False

    if modif_partielle:
        # NOUVEAU : toujours stocker l'info détectée sur le document lui-même,
        # que la circulaire visée (modif_partielle["ref_circulaire"]) existe
        # déjà en base ou non. Avant, rien n'était enregistré si l'ancienne
        # circulaire n'était pas encore uploadée, donc l'info restait
        # invisible partout sauf sur le message de succès de l'upload lui-même.
        doc.modifie_article_numero = modif_partielle["numero_article"]
        doc.modifie_ref_circulaire = modif_partielle["ref_circulaire"]
        db.commit()

        ancien_doc_ref = db.query(Document).filter(
            Document.numero_reference == modif_partielle["ref_circulaire"]
        ).first()
        if ancien_doc_ref:
            db.add(ModificationArticle(
                ancien_doc_id=ancien_doc_ref.id,
                numero_article=modif_partielle["numero_article"],
                nouveau_doc_id=doc.id,
            ))
            db.commit()
            modif_partielle_enregistree = True
        
    ref_remplacee = None if modif_partielle_enregistree else (remplace_reference_manuelle.strip() or None)
    a_verifier = False

    if not modif_partielle_enregistree and not ref_remplacee:
        detection = detecter_remplacement(file_path)
        ref_remplacee = detection["ref_remplacee"]
        a_verifier = detection["a_verifier"]

    if ref_remplacee:
        ancien_doc = db.query(Document).filter(
            Document.numero_reference == ref_remplacee
        ).first()
        if ancien_doc:
            ancien_doc.statut_validite = ValiditeEnum.EXPIRE
            ancien_doc.remplacee_par_id = doc.id
            doc.remplace_id = ancien_doc.id
            db.commit()
        else:
            a_verifier = True

    doc.a_verifier = a_verifier
    db.commit()

    # Indexation dans Qdrant (RAG)
    try:
        nb_chunks = index_pdf(file_path, {
            "filename": file.filename,
            "categorie": categorie,
            "circulaire_id": str(doc.id),
            "numero_reference": numero_reference or "",
            "statut_validite": doc.statut_validite.value,
            "langue": langue,   # NOUVEAU : "ar" ou "fr"
        })
        doc.status = StatusEnum.INDEXED
        doc.chunk_count = nb_chunks
        doc.indexed_at = datetime.utcnow()
        db.commit()

        if ref_remplacee and ancien_doc:
            mettre_a_jour_statut_qdrant(ancien_doc.id, "expire")

        if not ref_remplacee and not doc.a_verifier:
            candidat = detecter_candidat_semantique(doc.id, categorie, seuil=0.85, db_session=db)
            if candidat["candidat_id"]:
                doc.a_verifier = True
                doc.candidat_suggere_id = candidat["candidat_id"]
                doc.candidat_suggere_score = round(candidat["score"], 3)
                db.commit()

        # ── NOUVEAU : invalidation du cache après un upload réussi. Un
        # nouvel upload change toujours au moins un des deux caches
        # (documents_list : nouvelle ligne ; retrieve : nouveaux chunks
        # indexés, et potentiellement une ancienne circulaire passée à
        # "expire" ou un article devenu obsolète).
        cache_invalidate_namespace("documents_list")
        cache_invalidate_namespace("retrieve")

        return {
            "message": "Indexé",
            "chunks": nb_chunks,
            "doc_id": doc.id,
            "numero_reference": numero_reference,
            "remplace_doc_id": doc.remplace_id,
            # CORRECTION : référence lisible de l'ANCIENNE circulaire remplacée
            # (c'est ça qu'il faut afficher côté front, pas l'id interne brut)
            "remplace_numero_reference": ancien_doc.numero_reference if (doc.remplace_id and ancien_doc) else None,
            "remplace_nom_fichier": ancien_doc.original_name if (doc.remplace_id and ancien_doc) else None,
            "a_verifier": doc.a_verifier,
            "candidat_suggere_id": doc.candidat_suggere_id,
            # NOUVEAU : info sur la modification partielle si détectée
            "modification_partielle": {
                "numero_article": modif_partielle["numero_article"],
                "ref_circulaire": modif_partielle["ref_circulaire"],
                "enregistree": modif_partielle_enregistree,
            } if modif_partielle else None,
        }
    except Exception as e:
        doc.status = StatusEnum.ERROR
        db.commit()
        raise HTTPException(500, f"Erreur indexation : {e}")


@app.get("/admin/documents")
def list_documents(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)

    # ── NOUVEAU : cache -- cette liste est rechargée à chaque ouverture de
    # la page Documents côté front, mais ne change qu'aux évènements
    # d'écriture (upload, suppression, confirmation, rejet de suggestion),
    # qui invalident tous explicitement ce namespace ci-dessous.
    cache_hit = cache_get("documents_list", "all")
    if cache_hit is not None:
        return cache_hit

    docs = db.query(Document).order_by(Document.upload_date.desc()).all()
    result = []
    for d in docs:
        # CORRECTION : résoudre les id de remplacement en références lisibles
        # (numero_reference), pas juste l'id interne — c'est ce qui doit
        # s'afficher côté front, pas "remplace_id: 17"
        remplace_ref, remplace_nom = None, None
        if d.remplace_id:
            ancien = db.query(Document).filter(Document.id == d.remplace_id).first()
            if ancien:
                remplace_ref, remplace_nom = ancien.numero_reference, ancien.original_name

        remplacee_par_ref, remplacee_par_nom = None, None
        if d.remplacee_par_id:
            nouveau = db.query(Document).filter(Document.id == d.remplacee_par_id).first()
            if nouveau:
                remplacee_par_ref, remplacee_par_nom = nouveau.numero_reference, nouveau.original_name

        # NOUVEAU : modifications partielles (article par article), lues
        # directement depuis Document.modifie_article_numero /
        # modifie_ref_circulaire -- toujours renseignés dès la détection,
        # que la circulaire visée existe déjà en base ou non. (L'ancienne
        # version dépendait de ModificationArticle, qui ne s'enregistre que
        # si l'ancienne circulaire est déjà présente -- donc invisible sinon.)
        modifie_articles = []
        if d.modifie_article_numero and d.modifie_ref_circulaire:
            cible = db.query(Document).filter(
                Document.numero_reference == d.modifie_ref_circulaire
            ).first()
            modifie_articles.append({
                "numero_article": d.modifie_article_numero,
                "ref_circulaire": d.modifie_ref_circulaire,
                "nom_circulaire": cible.original_name if cible else None,
                "circulaire_en_base": cible is not None,  # utile pour signaler "pas encore uploadée"
            })

        # Sens inverse : quels autres documents déclarent modifier UN
        # ARTICLE de celui-ci (recherche par référence, pas par FK, pour la
        # même raison que ci-dessus).
        modifie_par_articles = []
        if d.numero_reference:
            modificateurs = db.query(Document).filter(
                Document.modifie_ref_circulaire == d.numero_reference
            ).all()
            for m in modificateurs:
                modifie_par_articles.append({
                    "numero_article": m.modifie_article_numero,
                    "ref_circulaire": m.numero_reference,
                    "nom_circulaire": m.original_name,
                })

        result.append({
            "id": d.id, "nom": d.original_name, "categorie": d.categorie,
            # .isoformat() : datetime brut n'est pas sérialisable en JSON
            # pour le cache Redis -- une chaîne ISO l'est, et le front la
            # parse déjà via `new Date(...)` donc rien à changer côté front.
            "statut": d.status, "chunks": d.chunk_count, "date": d.upload_date.isoformat() if d.upload_date else None,
            "numero_reference": d.numero_reference,
            "statut_validite": d.statut_validite.value if d.statut_validite else None,
            "remplace_id": d.remplace_id,
            "remplacee_par_id": d.remplacee_par_id,
            # ── NOUVEAU : références lisibles (pas d'id bruts) ──
            "remplace_numero_reference": remplace_ref,       # cette circulaire remplace X
            "remplace_nom_fichier": remplace_nom,
            "remplacee_par_numero_reference": remplacee_par_ref,  # cette circulaire est remplacée par Y
            "remplacee_par_nom_fichier": remplacee_par_nom,
            # ── NOUVEAU : modifications partielles (article par article) ──
            "modifie_articles": modifie_articles,          # ce doc modifie l'article X d'une autre circulaire
            "modifie_par_articles": modifie_par_articles,  # un article de ce doc a été modifié par une autre circulaire
            "a_verifier": d.a_verifier,
        })

    cache_set("documents_list", "all", value=result, ttl_seconds=120)
    return result


@app.get("/admin/documents/a-verifier")
def list_documents_a_verifier(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)
    docs = db.query(Document).filter(Document.a_verifier == True).all()
    result = []
    for d in docs:
        candidat_nom = None
        if d.candidat_suggere_id:
            candidat = db.query(Document).filter(Document.id == d.candidat_suggere_id).first()
            candidat_nom = candidat.original_name if candidat else None
        result.append({
            "id": d.id, "nom": d.original_name, "numero_reference": d.numero_reference,
            "date": d.upload_date,
            # ── NOUVEAU : suggestion issue de la similarité de contenu (cas 3)
            "candidat_suggere_id": d.candidat_suggere_id,
            "candidat_suggere_nom": candidat_nom,
            "candidat_suggere_score": d.candidat_suggere_score,
        })
    return result


class ConfirmerRemplacementRequest(BaseModel):
    ancien_doc_id: int


@app.post("/admin/documents/{doc_id}/confirmer-remplacement")
def confirmer_remplacement(
    doc_id: int,
    req: ConfirmerRemplacementRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)

    doc = db.query(Document).filter(Document.id == doc_id).first()
    ancien_doc = db.query(Document).filter(Document.id == req.ancien_doc_id).first()
    if not doc or not ancien_doc:
        raise HTTPException(404, "Document introuvable")

    ancien_doc.statut_validite = ValiditeEnum.EXPIRE
    ancien_doc.remplacee_par_id = doc.id
    doc.remplace_id = ancien_doc.id
    doc.a_verifier = False
    db.commit()

    # NOUVEAU : la base est déjà confirmée à ce stade -- si Qdrant est
    # injoignable (conteneur arrêté, mauvais QDRANT_URL, etc.), on ne veut
    # pas faire planter toute la requête en 500 pour un problème de
    # synchronisation secondaire. On le signale plutôt via un avertissement
    # dans la réponse, visible côté front, au lieu d'une erreur opaque.
    qdrant_warning = None
    try:
        mettre_a_jour_statut_qdrant(ancien_doc.id, "expire")
    except Exception as e:
        print(f"Erreur mise à jour Qdrant (confirmer-remplacement, doc {ancien_doc.id}) : {e}")
        qdrant_warning = "Remplacement confirmé en base, mais la synchronisation Qdrant a échoué — vérifiez que Qdrant est bien démarré."

    # ── NOUVEAU : invalidation -- CRITIQUE ici. Sans ça, le cache de
    # recherche ("retrieve") pourrait continuer à servir des chunks de
    # ancien_doc comme s'ils étaient encore actifs, jusqu'à expiration du
    # TTL (10 min). Invalidation systématique même si qdrant_warning est
    # présent : l'état en base a bien changé, c'est ce qui compte pour le
    # cache Redis (indépendant de Qdrant).
    cache_invalidate_namespace("documents_list")
    cache_invalidate_namespace("retrieve")

    return {
        "message": "Remplacement confirmé",
        "doc_id": doc.id,
        "ancien_doc_id": ancien_doc.id,
        "avertissement": qdrant_warning,
    }


@app.post("/admin/documents/{doc_id}/rejeter-suggestion")
def rejeter_suggestion(
    doc_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """NOUVEAU : contrairement à DELETE /admin/documents/{doc_id} qui supprime
    tout le document (fichier + index Qdrant), cet endpoint sert le bouton
    🗑 de l'onglet "À vérifier" -- il ne fait que rejeter la suggestion de
    remplacement/candidat sémantique. Le document reste indexé et consultable,
    seul le lien 'a_verifier' / 'candidat_suggere_id' est effacé."""
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)

    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document introuvable")

    doc.a_verifier = False
    doc.candidat_suggere_id = None
    doc.candidat_suggere_score = None
    db.commit()

    # ── NOUVEAU : invalidation -- le champ a_verifier apparaît dans la liste
    # mise en cache ("documents_list"), donc un rejet doit aussi la vider
    # (pas besoin de toucher "retrieve" ici : le statut_validite/contenu
    # indexé ne change pas, seule la métadonnée de suggestion change).
    cache_invalidate_namespace("documents_list")

    return {"message": "Suggestion rejetée", "doc_id": doc.id}


@app.delete("/admin/documents/{doc_id}")
def delete_document(
    doc_id: int,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user["role"] != "ADMIN":
        raise HTTPException(403)

    doc = db.query(Document).filter(Document.id == doc_id).first()

    if not doc:
        raise HTTPException(404, "Document introuvable")

    # Retirer les relations de remplacement
    db.query(Document).filter(
        Document.remplace_id == doc_id
    ).update(
        {"remplace_id": None}
    )

    db.query(Document).filter(
        Document.remplacee_par_id == doc_id
    ).update(
        {"remplacee_par_id": None}
    )

    db.commit()

    # NOUVEAU : avant, seule la ligne en base était supprimée -- le fichier
    # PDF restait orphelin sur le disque, et ses chunks restaient orphelins
    # dans Qdrant (pouvant continuer à ressortir dans les réponses du RAG
    # alors que le document n'existe plus). On nettoie les 3 maintenant.
    file_path = os.path.join(UPLOAD_DIR, doc.filename)
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception as e:
            print(f"Erreur suppression fichier {file_path} : {e}")

    try:
        supprimer_chunks_qdrant(doc.id)
    except Exception as e:
        print(f"Erreur suppression chunks Qdrant pour doc {doc.id} : {e}")

    # Suppression du document
    db.delete(doc)
    db.commit()

    # ── NOUVEAU : invalidation -- le document supprimé peut apparaître dans
    # des résultats de recherche déjà en cache ; ses chunks n'existent plus
    # dans Qdrant mais le cache Redis, lui, les garderait jusqu'au TTL.
    cache_invalidate_namespace("documents_list")
    cache_invalidate_namespace("retrieve")

    return {"message": "Document supprimé"}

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


class QuestionRequest(BaseModel):
    question: str
    session_id: str | None = None

@app.post("/question")
def question(req: QuestionRequest, current_user=Depends(get_current_user), db: Session = Depends(get_db)):

    # créer la session si elle n'existe pas encore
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

    # récupérer les 10 derniers échanges depuis la BDD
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

    # appeler le RAG avec le thread_id et l'historique
    result = ask(req.question, thread_id=str(session_id), history=history)

    # sauvegarder la nouvelle paire question/réponse en BDD
    conv = Conversation(
        session_id=session_id,
        user_id=current_user["id"],
        question=req.question,
        reponse=result["reponse"],
        sources=result["sources"]
    )
    db.add(conv)

    chat_session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if chat_session:
        chat_session.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(conv)

    return {**result, "conversation_id": conv.id, "session_id": session_id}


#historique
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


#Stat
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
    return [{
        "id": u.id, "username": u.username, "email": u.email,
        "role": u.role.value, "is_active": u.is_active, "created_at": u.created_at
    } for u in users]