from fastapi import FastAPI

from app.api.routes import router as system_router
from app.db.session import database_lifespan

app = FastAPI(title="Customer Churn API", lifespan=database_lifespan)
app.include_router(system_router)
