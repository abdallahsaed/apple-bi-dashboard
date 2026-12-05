# Portable container: builds the database at image build time, then serves it with gunicorn.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python etl/build_db.py
ENV PORT=8000
EXPOSE 8000
CMD gunicorn wsgi:app --workers 2 --threads 2 --timeout 120 --bind 0.0.0.0:$PORT
