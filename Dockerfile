FROM python:3.13-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    # add more languages if needed, e.g. tesseract-ocr-hin
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py pdf_ops.py auth.py viewer.py ./
COPY .env ./
EXPOSE 8443
CMD ["streamlit", "run", "app.py", "--server.port=8443", "--server.address=0.0.0.0"]
