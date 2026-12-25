FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --no-create-home app

COPY main.py start-server.sh ./
COPY modules ./modules
COPY sample_data ./sample_data

# Sessions are stored here. Mount a persistent volume at /data.
ENV DATA_DIR=/data
# The hosting platform decides which addresses reach this container.
ENV ALLOWED_HOSTS=*
ENV API_DOCS=false

CMD ["sh", "start-server.sh"]
