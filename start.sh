#!/bin/sh
# Starts the app at http://localhost:8321
cd "$(dirname "$0")" && exec uv run --env-file .env uvicorn app.main:app --port 8321
