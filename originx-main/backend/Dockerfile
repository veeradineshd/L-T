FROM openpolicyagent/opa:1.4.2-static AS opa

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libimage-exiftool-perl libsndfile1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=opa /opa /usr/local/bin/opa
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home app && chown -R app /srv/storage
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
