FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AI_DOCS_ENABLED=false \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
WORKDIR /srv/ai
ARG WITH_ENCODER=false
COPY requirements.txt requirements-training.txt requirements-encoder.txt ./
RUN if [ "$WITH_ENCODER" = "true" ]; then \
        python -m pip install --no-cache-dir uv==0.12.9 && \
        uv pip install --system --no-cache --torch-backend cpu -r requirements-encoder.txt; \
    else python -m pip install --no-cache-dir -r requirements.txt; fi && python -m pip check
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
COPY app/ app/
COPY training/ training/
COPY alembic/versions/ alembic/versions/
USER 10001:10001
EXPOSE 8010
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8010", "--no-access-log"]
