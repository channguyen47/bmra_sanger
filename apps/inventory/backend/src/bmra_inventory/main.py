"""Inventory Browser API entry point."""

from fastapi import FastAPI
from bmra_inventory.api.tables import router

app = FastAPI(title="BMRA Inventory Browser", version="0.1.0",
              docs_url="/api/inventory/v1/docs", openapi_url="/api/inventory/v1/openapi.json")
app.include_router(router, prefix="/api/inventory/v1")
