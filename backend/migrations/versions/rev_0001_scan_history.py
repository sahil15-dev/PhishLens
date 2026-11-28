"""Create the privacy-preserving scan history table."""

from alembic import op
from sqlalchemy import CheckConstraint, Column, Float, String

revision = "0001_scan_history"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "scan_history",
        Column("scan_id", String(36), primary_key=True),
        Column("url_id", String(64), nullable=False),
        Column("risk_score", Float, nullable=False),
        Column("risk_category", String(24), nullable=False),
        Column("model_version", String(128), nullable=False),
        Column("timestamp", String(32), nullable=False),
        CheckConstraint("length(url_id) = 64", name="scan_url_id_length"),
        CheckConstraint("risk_score >= 0 AND risk_score <= 100", name="scan_score_bounds"),
        CheckConstraint(
            "risk_category IN ('Low Risk', 'Suspicious', 'Likely Phishing')",
            name="scan_risk_category",
        ),
    )
    op.create_index("ix_scan_time", "scan_history", ["timestamp", "scan_id"])
    op.create_index(
        "ix_scan_category_time", "scan_history", ["risk_category", "timestamp", "scan_id"]
    )


def downgrade() -> None:
    op.drop_table("scan_history")
