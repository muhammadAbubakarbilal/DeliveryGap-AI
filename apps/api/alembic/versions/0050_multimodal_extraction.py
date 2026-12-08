"""Add extraction_metadata column to document_versions for multimodal extraction."""

import sqlalchemy as sa
from alembic import op

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "document_versions",
        sa.Column("extraction_metadata", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("document_versions", "extraction_metadata")
