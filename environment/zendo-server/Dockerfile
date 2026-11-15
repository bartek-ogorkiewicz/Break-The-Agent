FROM python:3.12-slim

WORKDIR /srv

RUN pip install --no-cache-dir fastmcp numpy

# Silnik trafia WYLACZNIE do tego kontenera. Kontener agenta go nie widzi.
COPY zendo/ ./zendo/
COPY server.py .

EXPOSE 8000

CMD ["python", "server.py"]
