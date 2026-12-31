"""Supabase access-token verification and rate limiting. There is no authentication bypass."""
import time
from collections import defaultdict, deque
from functools import lru_cache
import jwt
from app.core.config import get_settings
from app.core.exceptions import Unauthorized, Unavailable


@lru_cache
def _jwks(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{url}/auth/v1/.well-known/jwks.json", cache_keys=True)


def verify_token(token: str) -> dict:
    s = get_settings()
    try:
        alg = jwt.get_unverified_header(token).get("alg")
        if alg == "HS256" and s.supabase_jwt_secret:
            key, algorithms = s.supabase_jwt_secret, ["HS256"]
        elif alg in ("RS256", "ES256") and s.supabase_url:
            key, algorithms = _jwks(s.supabase_url.rstrip("/")).get_signing_key_from_jwt(token).key, [alg]
        else:
            raise Unauthorized("Token algorithm is not accepted by this server")
        issuer = f"{s.supabase_url.rstrip('/')}/auth/v1" if s.supabase_url else None
        return jwt.decode(token, key, algorithms=algorithms, audience="authenticated", issuer=issuer,
                          options={"require": ["exp", "sub", "aud"], "verify_iss": bool(issuer)})
    except jwt.PyJWKClientConnectionError as exc:
        raise Unavailable("Authentication keys could not be fetched") from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid or expired token") from exc


class RateLimiter:
    """In-memory sliding window. Per process: use a shared store when running several instances."""

    def __init__(self) -> None:
        self.hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str, limit: int) -> bool:
        now, q = time.monotonic(), self.hits[key]
        while q and q[0] < now - 60:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True
