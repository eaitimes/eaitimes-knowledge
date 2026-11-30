"""Short-lived browser login state and sessions for knowledge consumers."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from hmac import compare_digest

from redis.asyncio import Redis

STATE_TTL = 300
GRANT_TTL = 60
SESSION_TTL = 8 * 60 * 60
SESSION_PREFIX = "kcli_"
TOKEN_LENGTH = 43
TOKEN_PATTERN = rf"[A-Za-z0-9_-]{{{TOKEN_LENGTH}}}"


@dataclass(frozen=True)
class LoginFlow:
    challenge: str
    port: int
    provider_verifier: str


def _challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


class KnowledgeCliAuth:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    @staticmethod
    def _key(kind: str, secret: str) -> str:
        return f"knowledge:cli:{kind}:{hashlib.sha256(secret.encode()).hexdigest()}"

    async def start(self, challenge: str, port: int) -> tuple[str, str]:
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(32)
        flow = {"challenge": challenge, "port": port, "provider_verifier": verifier}
        await self._redis.set(self._key("state", state), json.dumps(flow), ex=STATE_TTL)
        return state, _challenge(verifier)

    async def finish_state(self, state: str, cookie: str) -> LoginFlow | None:
        if not re.fullmatch(TOKEN_PATTERN, state) or not compare_digest(
            state.encode(), cookie.encode()
        ):
            return None
        value = await self._redis.getdel(self._key("state", state))
        return LoginFlow(**json.loads(value)) if value else None

    async def grant(self, flow: LoginFlow, open_id: str, consumer_id: str) -> str:
        grant = secrets.token_urlsafe(32)
        owner = json.dumps([open_id, consumer_id])
        await self._redis.set(self._key("grant", grant + flow.challenge), owner, ex=GRANT_TTL)
        return grant

    async def exchange(self, grant: str, verifier: str) -> str | None:
        owner = await self._redis.getdel(self._key("grant", grant + _challenge(verifier)))
        if not owner:
            return None
        token = SESSION_PREFIX + secrets.token_urlsafe(32)
        await self._redis.set(self._key("session", token), owner, ex=SESSION_TTL)
        return token

    async def owner(self, token: str) -> tuple[str, str] | None:
        if not re.fullmatch(SESSION_PREFIX + TOKEN_PATTERN, token):
            return None
        owner = await self._redis.get(self._key("session", token))
        if not owner:
            return None
        open_id, consumer_id = json.loads(owner)
        return open_id, consumer_id

    async def revoke(self, token: str) -> None:
        if re.fullmatch(SESSION_PREFIX + TOKEN_PATTERN, token):
            await self._redis.delete(self._key("session", token))
