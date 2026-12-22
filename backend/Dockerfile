# Hugging Face Spaces (Docker SDK) — SlideScan AI Studio Backend
FROM python:3.11-slim

# Hugging Face Spaces runs containers as non-root UID 1000
RUN useradd -m -u 1000 user

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PORT=7860

WORKDIR /app

# Install Python dependencies first (cached Docker layer)
COPY --chown=user:user requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy backend source code
COPY --chown=user:user . .

USER user

EXPOSE 7860

# Start FastAPI on port 7860 (required by Hugging Face Spaces)
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-7860}"]
