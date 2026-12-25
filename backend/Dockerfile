# Production image for the Epic Collection Guide web app.
FROM python:3.14-slim

# uv, pinned to the version used locally so builds are repeatable
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=0 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first: this layer is reused until pyproject.toml or uv.lock change
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev

# Then the app code
COPY . .

# Run as an unprivileged user
RUN useradd --create-home appuser
USER appuser

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# sh expands $PORT (set by Railway; 8000 locally). exec then replaces sh with uvicorn,
# so the stop signal reaches uvicorn and it finishes open requests before exiting.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
