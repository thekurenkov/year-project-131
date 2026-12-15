from fastapi import FastAPI

from app.api.routes import router as system_router

app = FastAPI(title="Customer Churn API")
app.include_router(system_router)
