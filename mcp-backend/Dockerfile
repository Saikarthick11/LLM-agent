FROM python:3.10-slim


WORKDIR /app

RUN apt-get update && apt-get install -y \
    pkg-config \
    default-libmysqlclient-dev \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY mcp_backend.py .

EXPOSE 8001

CMD ["python", "mcp_backend.py"]