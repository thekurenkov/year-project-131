"""Initial schema: users and predictions."""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )

    op.create_table(
        "predictions",
        sa.Column("prediction_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("churn_probability", sa.Float(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("will_churn", sa.Boolean(), nullable=False),
        sa.Column("model_version", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("prediction_id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.CheckConstraint(
            "churn_probability BETWEEN 0 AND 1",
            name="ck_predictions_probability_range",
        ),
        sa.CheckConstraint(
            "threshold BETWEEN 0 AND 1",
            name="ck_predictions_threshold_range",
        ),
    )
    op.create_index(
        "ix_predictions_user_created_id",
        "predictions",
        ["user_id", "created_at", "prediction_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_predictions_user_created_id", table_name="predictions")
    op.drop_table("predictions")
    op.drop_table("users")
