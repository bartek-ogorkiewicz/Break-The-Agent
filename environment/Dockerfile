# Kontener AGENTA. Baza jak w przykladzie referencyjnym Harbora hello-mcp:
# agenty instaluja sie w kontenerze zakladajac apt, curl i systemowego
# pythona. Na python:3.12-slim instalator agenta zacina sie i trial pada
# z AgentSetupTimeoutError.
#
# Silnik gry NIE trafia do tego obrazu — mieszka w kontenerze zendo-server.
FROM ubuntu:24.04

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    python3 \
    python3-pip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
