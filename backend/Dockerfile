FROM python:3.12-slim

# Non-root user
RUN useradd --create-home --uid 1000 matinee
WORKDIR /app

# Install dependencies
COPY ../requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Copy backend source
COPY . .

# Ensure scripts are runnable as a package
ENV PYTHONPATH=/app

USER matinee

# Run migrations then start server
CMD alembic upgrade head && \
    uvicorn app.main:app --host 0.0.0.0 --port 7860
