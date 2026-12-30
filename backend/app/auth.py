"""用户认证、会话 Cookie 和受保护接口共用的鉴权依赖。"""

import hashlib
import os
from datetime import timedelta
from secrets import token_urlsafe
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from .db import get_db
from .identity import DEMO_ID_NUMBER
from .models import LoginSession, User
from .rules import utc_now
from .schemas import LoginInput, ProfileInput, RegisterInput

router = APIRouter(prefix='/auth', tags=['authentication'])
profile_router = APIRouter(tags=['authentication'])
Db = Annotated[AsyncSession, Depends(get_db)]
COOKIE = 'railway_session'
SESSION_AGE = timedelta(hours=8)
passwords = PasswordHash.recommended()
DUMMY_HASH = passwords.hash('unused-account-placeholder')


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def secure_cookie() -> bool:
    return os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'


async def current_user(request: Request, db: Db) -> User:
    token = request.cookies.get(COOKIE)
    if token:
        user = await db.scalar(
            select(User).join(LoginSession, LoginSession.user_id == User.id).where(
                LoginSession.token_digest == token_digest(token),
                LoginSession.expires_at > utc_now(),
            )
        )
        if user:
            return user
    raise HTTPException(401, '请先登录')


AuthUser = Annotated[User, Depends(current_user)]


def user_info(user: User) -> dict:
    number = user.id_number
    return {
        'username': user.username, 'display_name': user.display_name,
        'id_number_masked': f'{number[:6]}********{number[-4:]}' if number else None,
    }


@router.post('/register', status_code=201)
async def register(payload: RegisterInput, db: Db):
    if payload.id_number == DEMO_ID_NUMBER:
        raise HTTPException(409, '此身份证号为实训演示账号，请直接登录')
    user = User(username=uuid4().hex, id_number=payload.id_number, display_name=payload.display_name,
                password_hash=await run_in_threadpool(passwords.hash, payload.password))
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        if await db.scalar(select(User.id).where(User.id_number == payload.id_number)):
            raise HTTPException(409, '此身份证号已注册，请直接登录') from error
        raise
    return user_info(user)


@router.post('/login')
async def login(payload: LoginInput, request: Request, response: Response, db: Db):
    account = select(User).where(User.id_number == payload.id_number)
    user = await db.scalar(account)
    encoded = user.password_hash if user else DUMMY_HASH
    # 密码校验在工作线程完成，先归还数据库连接，避免占用查询连接池。
    await db.rollback()
    valid = await run_in_threadpool(passwords.verify, payload.password, encoded)
    if not user or not valid:
        raise HTTPException(401, '账号或密码错误')

    # 重新读取用户，避免签发会话时沿用已变更的凭据。
    user = await db.scalar(account)
    if not user or user.password_hash != encoded:
        raise HTTPException(401, '账号或密码错误')
    if old_token := request.cookies.get(COOKIE):
        await db.execute(delete(LoginSession).where(LoginSession.token_digest == token_digest(old_token)))
    token = token_urlsafe(32)
    db.add(LoginSession(token_digest=token_digest(token), user_id=user.id, expires_at=utc_now() + SESSION_AGE))
    await db.commit()
    response.set_cookie(
        COOKIE, token, max_age=int(SESSION_AGE.total_seconds()),
        httponly=True, secure=secure_cookie(), samesite='lax',
    )
    return user_info(user)


@router.get('/me')
async def me(user: AuthUser):
    return user_info(user)


@profile_router.patch('/profile')
async def update_profile(payload: ProfileInput, user: AuthUser, db: Db):
    user.display_name = payload.display_name
    await db.commit()
    return user_info(user)


@router.post('/logout', status_code=204)
async def logout(request: Request, response: Response, db: Db):
    if token := request.cookies.get(COOKIE):
        await db.execute(delete(LoginSession).where(LoginSession.token_digest == token_digest(token)))
        await db.commit()
    response.delete_cookie(COOKIE, httponly=True, secure=secure_cookie(), samesite='lax')
