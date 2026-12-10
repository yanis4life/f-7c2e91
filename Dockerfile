FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 POETRY_VIRTUALENVS_CREATE=false
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libraqm0 ca-certificates && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir poetry==2.2.1
WORKDIR /service
COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root --no-interaction
COPY app ./app
COPY scripts ./scripts
COPY theme.yaml ./theme.yaml
RUN python scripts/fetch_assets.py && useradd --uid 10001 --create-home runner && mkdir data && chown runner:runner data
USER runner
CMD ["python", "-m", "app.main", "serve"]
