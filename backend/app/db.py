"""创建每个服务进程的连接池，并为每次请求提供异步数据库会话。"""

import os
from collections.abc import AsyncIterator
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

BACKEND_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_ROOT / '.env')


def database_url() -> str:
    url = os.environ.get('DATABASE_URL', '')
    if not url.startswith('mysql+aiomysql://'):
        raise RuntimeError('Set DATABASE_URL to a mysql+aiomysql:// connection URL.')
    return url


def make_engine(url: str | None = None):
    return create_async_engine(
        url or database_url(),
        hide_parameters=True,
        isolation_level='READ COMMITTED',
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=int(os.getenv('DB_POOL_SIZE', '10')),
        max_overflow=int(os.getenv('DB_MAX_OVERFLOW', '5')),
        pool_timeout=10,
    )


def make_sessions(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    # 写操作显式提交，异常退出时关闭会话并回滚未提交事务。
    async with request.app.state.sessions() as session:
        yield session
