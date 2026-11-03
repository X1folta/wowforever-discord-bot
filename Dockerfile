FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src

# CPU-Torch hält das Image deutlich kleiner als die Standardvariante mit CUDA.
RUN pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install . \
    && mkdir /models && chown nobody /models

# Das Volume übernimmt den Besitzer von /models, der Modell-Download braucht Schreibrechte.
USER nobody
