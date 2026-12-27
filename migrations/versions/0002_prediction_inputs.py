"""Store prediction inputs and model application duration."""

import sqlalchemy as sa
from alembic import op

revision = "0002_prediction_inputs"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("predictions", sa.Column("inputs", sa.JSON(), nullable=False))
    op.add_column("predictions", sa.Column("duration_ms", sa.Float(), nullable=False))
    op.create_check_constraint(
        "ck_predictions_duration", "predictions", "duration_ms >= 0"
    )


def downgrade() -> None:
    op.drop_constraint("ck_predictions_duration", "predictions", type_="check")
    op.drop_column("predictions", "duration_ms")
    op.drop_column("predictions", "inputs")
