FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr=5.5.0-1+b1 tesseract-ocr-eng poppler-utils=25.03.0-5+deb13u4 \
    fonts-liberation && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.lock pyproject.toml README.md ./
RUN pip install --no-cache-dir -r requirements.lock && useradd --create-home --uid 10001 fintessera
COPY apps/api apps/api
COPY fixtures fixtures
COPY tests tests
RUN pip install --no-deps --no-cache-dir . && mkdir -m 0770 /parser && chown fintessera:fintessera /app /parser
USER fintessera
EXPOSE 8000
CMD ["fintessera", "serve", "--host", "0.0.0.0", "--port", "8000"]
