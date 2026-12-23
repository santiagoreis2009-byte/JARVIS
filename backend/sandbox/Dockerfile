# Imagem da sandbox Python do JARVIS (construir uma vez):
#   docker build -t jarvis-sandbox-python backend/sandbox
FROM python:3.13-slim

RUN pip install --no-cache-dir pytest \
    && mkdir /deps \
    && chmod 1777 /deps
