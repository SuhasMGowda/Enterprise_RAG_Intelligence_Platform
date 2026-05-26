from dataclasses import dataclass
import hashlib
import hmac


DEMO_PASSWORD = "demo-password"
_SALT = b"enterprise-rag-demo"


@dataclass(frozen=True)
class DemoUser:
    username: str
    display_name: str
    role: str
    department: str
    password_hash: str


def hash_password(password: str) -> str:
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), _SALT, 120_000)
    return digest.hex()


def verify_password(password: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_password(password), stored_hash)


_PASSWORD_HASH = hash_password(DEMO_PASSWORD)

DEMO_USERS: dict[str, DemoUser] = {
    "alice": DemoUser("alice", "Alice Employee", "employee", "operations", _PASSWORD_HASH),
    "hannah": DemoUser("hannah", "Hannah HR", "hr", "hr", _PASSWORD_HASH),
    "frank": DemoUser("frank", "Frank Finance", "finance_manager", "finance", _PASSWORD_HASH),
    "sam": DemoUser("sam", "Sam Security", "security_admin", "security", _PASSWORD_HASH),
    "erin": DemoUser("erin", "Erin Engineering", "engineering_lead", "engineering", _PASSWORD_HASH),
    "eva": DemoUser("eva", "Eva Executive", "executive", "executive", _PASSWORD_HASH),
    "adam": DemoUser("adam", "Adam Auditor", "auditor", "audit", _PASSWORD_HASH),
}


def authenticate_user(username: str, password: str) -> DemoUser | None:
    user = DEMO_USERS.get(username.lower())
    if not user or not verify_password(password, user.password_hash):
        return None
    return user
