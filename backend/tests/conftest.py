import os

# src.config builds its settings on import, and CI has no .env file.
for name, value in {
    "POSTGRES_HOST": "localhost",
    "POSTGRES_PORT": "5432",
    "POSTGRES_USER": "test",
    "POSTGRES_PASSWORD": "test",
    "POSTGRES_DB": "test",
}.items():
    os.environ.setdefault(name, value)
