FROM python:3.13-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/ ./backend/
COPY public_demo/agent_cases/ ./public_demo/agent_cases/
COPY public_demo/research_fit/ ./public_demo/research_fit/
COPY public_demo/questionnaire/ ./public_demo/questionnaire/
RUN useradd --create-home --uid 10001 demo
USER demo
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8000"]
