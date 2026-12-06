FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY requirements.lock pyproject.toml README.md ./
RUN pip install --no-cache-dir -r requirements.lock && useradd --create-home --uid 10001 fintessera
COPY apps/api apps/api
COPY fixtures fixtures
COPY tests tests
RUN pip install --no-deps --no-cache-dir . && chown fintessera:fintessera /app
USER fintessera
EXPOSE 8000
CMD ["fintessera", "serve", "--host", "0.0.0.0", "--port", "8000"]
