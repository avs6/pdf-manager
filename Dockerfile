FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN pip install --no-cache-dir --upgrade pip

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py pdf_ops.py ./

EXPOSE 8443

CMD ["streamlit", "run", "app.py", "--server.port=8443", "--server.address=0.0.0.0"]
