"""Reopen standard comparisons that still await same-root verification."""

import sqlalchemy as sa
from alembic import op

revision = "0019_standard_pending"
down_revision = "0018_queue_controls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE analysis_move
            SET verification_status = 'pending', unresolved_reason = NULL
            WHERE verification_status = 'unresolved'
              AND unresolved_reason IN (
                'mate_transition_requires_same_root_evidence',
                'equivalence_requires_same_root_evidence'
              )
              AND verification_id IS NULL
              AND verification_reference_id IS NULL
              AND run_id IN (
                SELECT id FROM analysis_run
                WHERE methodology_version = 'standard-v1'
                  AND evaluation_version = 'native-wdl-v1'
                  AND classification_version = 'experimental-v1'
              )
            """
        )
    )


def downgrade() -> None:
    # Pending is already supported by the older schema. Keep the recovered status.
    pass
