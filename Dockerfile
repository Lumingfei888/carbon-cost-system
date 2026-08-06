# 碳成本综合测算系统 - 后端镜像
# 多阶段构建：依赖层缓存 + 运行层精简
FROM python:3.8-slim AS base

# 时区与基础环境
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 系统依赖（openpyxl 纯 Python，仅需 ca-certificates 与 tzdata）
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates tzdata \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装依赖（利用 Docker 层缓存，代码变动不重装依赖）
COPY requirements.txt .
RUN pip install -r requirements.txt

# 再拷贝代码
COPY main.py ./main.py
COPY app/ ./app/
COPY func/ ./func/

# 容器内默认监听 8000
EXPOSE 8000

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3); sys.exit(0)" || exit 1

# 启动命令
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
