FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FASTEMBED_CACHE_PATH=/models

WORKDIR /app

RUN addgroup --system graphmind \
    && adduser --system --ingroup graphmind --home /home/graphmind --create-home graphmind \
    && mkdir -p /models \
    && chown -R graphmind:graphmind /models /home/graphmind

COPY pyproject.toml ./
COPY app ./app
RUN pip install --upgrade pip && pip install .

USER graphmind
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
