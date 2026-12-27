"""Uvicorn entrypoint exposing `app`."""

from app.api.app import create_app

app = create_app()
