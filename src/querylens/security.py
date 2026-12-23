import secrets
import threading
import time
from collections import deque

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from sqlalchemy import select

from .persistence import AuditEvent, User

bearer = Depends(HTTPBearer(auto_error=False))


class Security:
    def __init__(self, db, key):
        self.db, self.key = db, key
        if len(key) < 32:
            raise ValueError("Require at least 32 secret bytes")
        self.hasher = PasswordHasher(memory_cost=32768, parallelism=1)
        self.dummy = self.hasher.hash(secrets.token_hex())
        self.limit = threading.BoundedSemaphore(2)
        self.requests = {}

    def login(self, name, password):
        if not self.limit.acquire(False):
            raise HTTPException(429, "Login busy")
        try:
            with self.db.session() as s:
                account = s.scalar(select(User).filter_by(username=name))
                try:
                    self.hasher.verify(
                        account.password_hash if account else self.dummy, password
                    )
                except VerificationError:
                    account = None
                s.add(
                    AuditEvent(
                        actor_id=account.id if account else None,
                        action="login" if account else "login failure",
                    )
                )
            if not account:
                raise HTTPException(401, "Invalid credentials")
            return {
                "access_token": jwt.encode(
                    {
                        "sub": account.id,
                        "aud": "querylens",
                        "exp": int(time.time()) + 3600,
                    },
                    self.key,
                    algorithm="HS256",
                ),
                "role": account.role,
            }
        finally:
            self.limit.release()

    def user(self, token=bearer):
        if token:
            try:
                claims = jwt.decode(
                    token.credentials,
                    self.key,
                    algorithms=["HS256"],
                    audience="querylens",
                    options={"require": ["exp", "sub"]},
                )
                with self.db.session() as s:
                    account = s.get(User, claims["sub"])
                    if account:
                        return account
            except jwt.InvalidTokenError:
                pass
        raise HTTPException(401, "Login required")

    async def guard(self, request: Request, call_next):
        rid = secrets.token_hex(12)
        login = request.url.path.rstrip("/").endswith("/token")
        peer = (request.client.host if request.client else "-", login)
        now = time.monotonic()
        if len(self.requests) >= 2048:
            self.requests = {
                k: v for k, v in self.requests.items() if v and v[-1] > now - 60
            }
        times = (
            self.requests.setdefault(peer, deque())
            if len(self.requests) < 2048
            else self.requests.get(peer)
        )
        while times and times[0] <= now - 60:
            times.popleft()

        def error(code, message):
            return JSONResponse(
                {"detail": message, "request_id": rid}, status_code=code
            )

        size = request.headers.get("content-length", "0")
        if times is None or len(times) >= (10 if login else 240):
            response = error(429, "Retry later")
        elif (
            "transfer-encoding" in request.headers
            or not size.isdecimal()
            or len(size) > 8
            or int(size) > 131072
        ):
            response = error(413, "Request too large or streamed")
        elif request.method == "POST" and "content-length" not in request.headers:
            response = error(411, "Length required")
        else:
            times.append(now)
            try:
                response = await call_next(request)
            except Exception:  # noqa: BLE001 - isolate untrusted input and redact driver errors
                response = error(500, "Request failed")
        response.headers.update(
            {
                "X-Request-ID": rid,
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
            }
        )
        return response
