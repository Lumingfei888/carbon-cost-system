"""FastAPI 应用入口。

职责：
- 创建 FastAPI 应用，配置 CORS
- 注册路由（碳市场品种配置 / 自产数据 / 外购数据 / 测算）
- 启动时写入示例数据（内存存储）
- 根路径健康检查
"""
from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from func.store import store
from app.routers import (carbon_router, self_router, purchased_router, template_router,
    doc_router, calc_router)


# 启动时写入示例数据
if os.environ.get("SEED_SAMPLE_DATA", "1") != "0":
    store.seed_sample()


app = FastAPI(
    title="碳成本综合测算系统",
    description="钢铁/建材企业「自产石灰 vs 外购石灰」碳成本综合测算 API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in [carbon_router, self_router, purchased_router, template_router,
               doc_router, calc_router]:
    app.include_router(router)


@app.get("/", tags=["系统"])
def root():
    return {"message": "碳成本综合测算系统 API", "docs": "/docs", "redoc": "/redoc"}


@app.get("/api/health", tags=["系统"])
def health():
    return {"status": "ok", "service": "carbon-cost-api"}


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("APP_HOST", "0.0.0.0")
    port = int(os.environ.get("APP_PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=False)
