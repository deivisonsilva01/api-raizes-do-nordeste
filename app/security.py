import base64, hashlib, hmac, json, secrets, time
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.config import JWT_SECRET, JWT_EXPIRES_MINUTES
from app.database import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)
PBKDF2_ITERATIONS = 310_000

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64(salt)}${_b64(digest)}"

def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt, expected = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        actual = _b64(hashlib.pbkdf2_hmac("sha256", password.encode(), base64.urlsafe_b64decode(salt + "=="), int(iterations)))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False

def create_access_token(user: User) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": str(user.id), "perfil": user.perfil, "iat": now, "exp": now + JWT_EXPIRES_MINUTES * 60}
    unsigned = f"{_b64(json.dumps(header, separators=(',', ':')).encode())}.{_b64(json.dumps(payload, separators=(',', ':')).encode())}"
    signature = hmac.new(JWT_SECRET.encode(), unsigned.encode(), hashlib.sha256).digest()
    return f"{unsigned}.{_b64(signature)}"

def decode_access_token(token: str) -> dict:
    try:
        head, body, signature = token.split(".")
        unsigned = f"{head}.{body}"
        expected = _b64(hmac.new(JWT_SECRET.encode(), unsigned.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("assinatura inválida")
        payload = json.loads(base64.urlsafe_b64decode(body + "=="))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("token expirado")
        return payload
    except Exception as exc:
        raise ValueError("token inválido") from exc

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not credentials:
        raise HTTPException(status_code=401, detail={"error": "NAO_AUTENTICADO", "message": "Informe um token Bearer válido."})
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail={"error": "TOKEN_INVALIDO", "message": "O token é inválido ou expirou."})
    user = db.get(User, user_id)
    if not user or not user.ativo:
        raise HTTPException(status_code=401, detail={"error": "USUARIO_INATIVO", "message": "Usuário não encontrado ou inativo."})
    return user

def require_roles(*roles: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.perfil not in roles:
            raise HTTPException(status_code=403, detail={"error": "PERMISSAO_NEGADA", "message": "Seu perfil não permite esta operação."})
        return user
    return dependency
