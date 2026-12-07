# Receita da imagem do App ODS.
# Construir:  docker compose build      Rodar:  docker compose up -d

# 1. Ponto de partida: Python oficial, versão enxuta
FROM python:3.12-slim

# 2. Ajustes do Python e do pip para contêineres
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 3. LibreOffice (só o editor de textos, sem interface) para gerar o PDF do relatório,
#    e fontes livres. Camada separada: muda pouco e fica em cache entre as construções.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-writer-nogui \
       fonts-liberation fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# 4. Usuário sem privilégios de administrador (segurança)
RUN useradd --create-home --uid 1000 ods && mkdir -p /app/dados /app/backups \
    && chown ods /app/dados /app/backups

# 5. Copia o código e instala o app com a interface web
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY .streamlit ./.streamlit
COPY demo ./demo
RUN pip install ".[app]"

USER ods
EXPOSE 8501

# 6. Verificação de saúde: o Docker consulta o app a cada 30 s
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

# 7. Comando que inicia o app (sem envio de estatísticas de uso para fora)
CMD ["streamlit", "run", "src/ods_app/app.py", \
     "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", \
     "--browser.gatherUsageStats=false", "--client.toolbarMode=minimal"]
