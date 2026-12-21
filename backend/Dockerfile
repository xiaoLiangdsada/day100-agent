FROM ghcr.io/astral-sh/uv:0.12.8 AS uv
FROM python:3.12-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra media --no-install-project && useradd -u 10001 -m day
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng fonts-wqy-zenhei fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN mkdir /courses && chown day /courses
COPY --chown=day . .
USER day
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
