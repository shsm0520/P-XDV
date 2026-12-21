FROM python:3.12-slim-bookworm AS api
WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.115.12 uvicorn==0.34.2 'psycopg[binary]==3.2.9'
COPY api.py .
USER nobody
CMD ["uvicorn","api:app","--host","0.0.0.0","--port","8000"]

FROM api AS worker
USER root
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 libreadline8 && rm -rf /var/lib/apt/lists/*
COPY --from=gprom /opt/gprom /opt/gprom
ENV LD_LIBRARY_PATH=/opt/gprom/lib
USER nobody
CMD ["uvicorn","api:worker","--host","0.0.0.0","--port","8000","--limit-concurrency","4"]
