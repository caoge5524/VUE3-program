"""FastAPI 应用入口，负责生命周期、公共中间件和路由挂载。"""

import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, TimeoutError

from . import auth, catalog, orders
from .db import make_engine, make_sessions


def create_app():
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine()
        app.state.sessions = make_sessions(engine)
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title='12306 铁路购票实训 API', version='1.0.0', lifespan=lifespan)
    trusted_origins = {item.strip() for item in os.getenv('TRUSTED_ORIGINS', '').split(',') if item.strip()}

    @app.middleware('http')
    async def api_headers(request: Request, call_next):
        if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
            origin = request.headers.get('origin')
            allowed = origin in trusted_origins if origin else True
            same_origin = bool(origin and urlsplit(origin).netloc == request.url.netloc
                               and urlsplit(origin).scheme == request.url.scheme)
            if not (allowed or same_origin):
                return JSONResponse({'detail': '请求来源无效'}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.exception_handler(OperationalError)
    @app.exception_handler(TimeoutError)
    async def database_unavailable(request: Request, error: Exception):
        return JSONResponse({'detail': '数据库暂时不可用，请稍后重试'}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        if request.url.path.startswith('/api/v1/auth/'):
            details = [{key: item[key] for key in ('loc', 'msg', 'type')} for item in error.errors()]
            return JSONResponse({'detail': details}, status_code=422)
        return await request_validation_exception_handler(request, error)

    @app.get('/api/v1/health')
    async def health(request: Request):
        async with request.app.state.sessions() as db:
            await db.execute(text('SELECT 1'))
        return {'status': 'ok'}

    for router in (auth.router, auth.profile_router, catalog.router, orders.router):
        app.include_router(router, prefix='/api/v1')
    return app


app = create_app()
