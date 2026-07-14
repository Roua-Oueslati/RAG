# backend/cache.py
import redis
import json
import hashlib
import os
from dotenv import load_dotenv

load_dotenv()

redis_client = redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    decode_responses=True,   # récupère des str, pas des bytes
)


def _hash_key(*parts) -> str:
    """Construit une clé de cache stable à partir de plusieurs éléments
    (ex: la question + un filtre). On hash pour éviter des clés trop longues
    ou contenant des caractères spéciaux (accents, ponctuation arabe...)."""
    brut = "|".join(str(p) for p in parts)
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


def cache_get(namespace: str, *key_parts):
    """Récupère une valeur du cache. Retourne None si absente ou expirée.
    namespace = préfixe logique (ex: 'retrieve', 'documents_list') pour
    pouvoir vider un groupe de clés sans toucher aux autres."""
    key = f"{namespace}:{_hash_key(*key_parts)}"
    valeur = redis_client.get(key)
    return json.loads(valeur) if valeur else None


def cache_set(namespace: str, *key_parts, value, ttl_seconds: int = 600):
    """Stocke une valeur avec une durée de vie (TTL). Passé ce délai, Redis
    supprime automatiquement la clé -- pas besoin de la nettoyer nous-même."""
    key = f"{namespace}:{_hash_key(*key_parts)}"
    redis_client.setex(key, ttl_seconds, json.dumps(value))


def cache_invalidate_namespace(namespace: str):
    """Supprime TOUTES les clés d'un namespace d'un coup -- utilisé quand un
    document change (upload, suppression, remplacement confirmé) pour éviter
    de servir des résultats obsolètes avant l'expiration naturelle du TTL."""
    cursor = 0
    while True:
        cursor, keys = redis_client.scan(cursor, match=f"{namespace}:*", count=200)
        if keys:
            redis_client.delete(*keys)
        if cursor == 0:
            break