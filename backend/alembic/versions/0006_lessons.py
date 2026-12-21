"""Install eight original narrated lessons without touching existing plans or content."""

from alembic import op
from app.bootstrap_lessons import bootstrap_lessons

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bootstrap_lessons(op.get_bind())


def downgrade() -> None:
    # Data-only migration. Keep entries which may have been edited or cited by a plan.
    pass
