from dotenv import load_dotenv
from fastapi import FastAPI

from app.api.routes import router as system_router
from app.db.session import database_lifespan
from app.logging_config import configure_logging

load_dotenv()
configure_logging()

app = FastAPI(title="Customer Churn API", lifespan=database_lifespan)
app.include_router(system_router)