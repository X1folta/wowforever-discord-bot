FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml ./

# Abhängigkeiten in eigener Schicht, damit Code-Änderungen in Sekunden deployt sind.
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']))" > requirements.txt \
    && pip install -r requirements.txt \
    && mkdir /models && chown nobody /models

COPY src ./src
RUN pip install --no-deps .
# Goldset und Baselines für die Prüfung eines Graph-Updates im Bot, Einzelläufe bleiben draussen.
COPY eval ./eval

# Das Volume übernimmt den Besitzer von /models, der Modell-Download braucht Schreibrechte.
USER nobody
