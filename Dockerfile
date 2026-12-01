FROM python:3.12-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends ghostscript && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

ENV DATA_DIR=/data
ENV TZ=Europe/Berlin
VOLUME ["/data"]

EXPOSE 8080 25

CMD ["python", "-u", "/app/app.py"]
