FROM python:3.11-slim

WORKDIR /app

# Install dependencies first (layer caching)
COPY src/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY .env .env
COPY src/ src/

# Default command (overridden by docker-compose per service)
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
