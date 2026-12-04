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

# 3. Usuário sem privilégios de administrador (segurança)
RUN useradd --create-home --uid 1000 ods && mkdir -p /app/dados && chown ods /app/dados

# 4. Copia o código e instala o app com a interface web
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install ".[app]"

USER ods
EXPOSE 8501

# 5. Verificação de saúde: o Docker consulta o app a cada 30 s
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

# 6. Comando que inicia o app (sem envio de estatísticas de uso para fora)
CMD ["streamlit", "run", "src/ods_app/app.py", \
     "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", \
     "--browser.gatherUsageStats=false", "--client.toolbarMode=minimal"]
