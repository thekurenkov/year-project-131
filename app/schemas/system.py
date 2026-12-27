from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr

NonNegativeInt = Annotated[int, Field(ge=0)]
Probability = Annotated[float, Field(ge=0, le=1)]
DurationMs = Annotated[float, Field(ge=0, allow_inf_nan=False)]
YesNo = Literal["Yes", "No"]
InternetOption = Literal["Yes", "No", "No internet service"]
Charge = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class HealthResponse(BaseModel):
    status: Literal["ok"]


class InfoResponse(BaseModel):
    name: str
    description: str
    model: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: Annotated[int, Field(gt=0)]


class PredictionRequest(BaseModel):
    """19 исходных признаков Telco, соответствующих сохранённому Pipeline."""

    model_config = ConfigDict(extra="forbid")

    gender: Literal["Female", "Male"]
    SeniorCitizen: Literal[0, 1]
    Partner: YesNo
    Dependents: YesNo
    tenure: NonNegativeInt
    PhoneService: YesNo
    MultipleLines: Literal["Yes", "No", "No phone service"]
    InternetService: Literal["DSL", "Fiber optic", "No"]
    OnlineSecurity: InternetOption
    OnlineBackup: InternetOption
    DeviceProtection: InternetOption
    TechSupport: InternetOption
    StreamingTV: InternetOption
    StreamingMovies: InternetOption
    Contract: Literal["Month-to-month", "One year", "Two year"]
    PaperlessBilling: YesNo
    PaymentMethod: Literal[
        "Electronic check",
        "Mailed check",
        "Bank transfer (automatic)",
        "Credit card (automatic)",
    ]
    MonthlyCharges: Charge
    TotalCharges: Charge


class PredictionResponse(BaseModel):
    prediction_id: UUID
    churn_probability: Probability
    will_churn: bool
    threshold: Probability
    model_version: str
    created_at: AwareDatetime


class HistoryItem(PredictionResponse):
    inputs: PredictionRequest
    duration_ms: DurationMs


class HistoryResponse(BaseModel):
    items: list[HistoryItem]
    limit: Annotated[int, Field(ge=1, le=100)]
    offset: NonNegativeInt
    total: NonNegativeInt


class DeleteHistoryResponse(BaseModel):
    deleted_count: NonNegativeInt


class StatsResponse(BaseModel):
    window_hours: Annotated[int, Field(ge=1, le=168)]
    calls: NonNegativeInt
    p50_ms: DurationMs | None
    p95_ms: DurationMs | None
    p99_ms: DurationMs | None


USERNAME_PATTERN = r"^[A-Za-z0-9_-]+$"


class RegisterRequest(BaseModel):
    username: Annotated[
        str,
        Field(min_length=1, max_length=100, pattern=USERNAME_PATTERN),
    ]
    password: Annotated[SecretStr, Field(min_length=12, max_length=128)]

class RegisterResponse(BaseModel):
    id: int
    username: str
