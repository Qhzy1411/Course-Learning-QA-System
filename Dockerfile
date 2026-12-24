FROM python:3.12-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ATLAS_DATA=/var/lib/atlas
WORKDIR /srv/atlas
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -r -m atlas && mkdir -p /var/lib/atlas && chown atlas /var/lib/atlas
COPY services ./services
COPY tools/seed.py tools/materials.py ./tools/
COPY web ./web
USER atlas

FROM runtime AS inference
USER root
COPY requirements-model.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && pip install --no-cache-dir -r requirements-model.txt
USER atlas
CMD ["python","-m","services.model"]
