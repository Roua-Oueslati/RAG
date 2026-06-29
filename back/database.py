# backend/database.py
from sqlalchemy import create_engine, Column, String, Integer, DateTime, Text, Enum, ForeignKey, JSON
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from datetime import datetime
import enum, os, uuid
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://rag:rag123@localhost:5432/rag_db")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

# ── Dépendance FastAPI
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class RoleEnum(str, enum.Enum):
    ADMIN = "ADMIN"
    USER  = "USER"

class User(Base):
    __tablename__ = "users"
    id         = Column(Integer, primary_key=True, index=True)
    username   = Column(String(50), unique=True, nullable=False)
    email      = Column(String(100), unique=True)
    password   = Column(String(255), nullable=False)   # bcrypt hash
    role       = Column(Enum(RoleEnum), default=RoleEnum.USER)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_active  = Column(Integer, default=1)

    documents     = relationship("Document", back_populates="uploaded_by_user")
    conversations = relationship("Conversation", back_populates="user")
    chat_sessions = relationship("ChatSession", back_populates="user")


class StatusEnum(str, enum.Enum):
    PENDING = "pending"
    INDEXED = "indexed"
    ERROR   = "error"

class Document(Base):
    __tablename__ = "documents"
    id            = Column(Integer, primary_key=True, index=True)
    filename      = Column(String(255), nullable=False)   # nom sur disque
    original_name = Column(String(255), nullable=False)   # nom original PDF
    categorie     = Column(String(100), default="general")
    upload_date   = Column(DateTime, default=datetime.utcnow)
    indexed_at    = Column(DateTime, nullable=True)
    status        = Column(Enum(StatusEnum), default=StatusEnum.PENDING)
    chunk_count   = Column(Integer, default=0)
    uploaded_by   = Column(Integer, ForeignKey("users.id"))

    uploaded_by_user = relationship("User", back_populates="documents")


class Category(Base):
    __tablename__ = "categories"
    id   = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)

class FeedbackEnum(str, enum.Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"

class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id         = Column(String(36), primary_key=True, index=True, default=lambda: str(uuid.uuid4()))
    user_id    = Column(Integer, ForeignKey("users.id"))
    title      = Column(String(255), default="Nouvelle conversation")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user       = relationship("User", back_populates="chat_sessions")
    messages   = relationship("Conversation", back_populates="session", cascade="all, delete-orphan")

class Conversation(Base):
    __tablename__ = "conversations"
    id        = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(36), ForeignKey("chat_sessions.id"), nullable=True)
    user_id   = Column(Integer, ForeignKey("users.id"))
    question  = Column(Text, nullable=False)
    reponse   = Column(Text, nullable=False)
    sources   = Column(JSON, nullable=True)   # [{fichier, page, categorie}]
    timestamp = Column(DateTime, default=datetime.utcnow)
    feedback  = Column(Enum(FeedbackEnum), nullable=True)

    user    = relationship("User", back_populates="conversations")
    session = relationship("ChatSession", back_populates="messages")


def init_db():
    Base.metadata.create_all(bind=engine)
    
    # Initialize basic categories if none exist
    db = SessionLocal()
    try:
        if db.query(Category).count() == 0:
            default_categories = ["general", "credits", "conformite", "epargne", "change", "risques"]
            for cat in default_categories:
                db.add(Category(name=cat))
            db.commit()
    except Exception as e:
        print("Erreur initialisation catégories:", e)
    finally:
        db.close()