# backend/auth.py
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from passlib.context import CryptContext
from datetime import datetime, timedelta
from database import SessionLocal, User, get_db
from sqlalchemy.orm import Session

import os


SECRET_KEY = os.getenv("SECRET_KEY", "changeme")
ALGORITHM = "HS256"
pwd_context = CryptContext(schemes=["bcrypt"])
bearer = HTTPBearer()


def verify_password(plain, hashed):
    return pwd_context.verify(plain, hashed)

def get_user_from_db(username: str):
    """Récupère un utilisateur depuis la base de données."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        return user
    finally:
        db.close()

def create_access_token(data: dict):
    data["exp"] = datetime.utcnow() + timedelta(hours=8)
    return jwt.encode(data, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db)
):
    try:
        payload = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user = db.query(User).filter(User.username == payload["sub"]).first()
        if not user:
            raise HTTPException(401, "Utilisateur introuvable")
        return {
            "id": user.id,
            "username": user.username,
            "role": user.role.value,
            "is_active": user.is_active
        }
    except JWTError:
        raise HTTPException(401, "Token invalide")