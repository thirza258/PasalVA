FROM pytorch/pytorch:2.10.0-cuda13.0-cudnn9-runtime
FROM ollama/ollama:latest
WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8000"]