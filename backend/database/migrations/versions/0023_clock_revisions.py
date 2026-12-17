"""Track the archive inputs used by Time Analytics in the scoped revision ledger."""

from importlib import import_module

from alembic import op

revision = "0023_clock_revisions"
down_revision = "0022_analytics_revision"
branch_labels = None
depends_on = None

ledger = import_module("backend.database.migrations.versions.0022_analytics_revision")


def replace_triggers(clock: bool) -> None:
    source_fields = ledger.SOURCE_FIELDS + (("original_pgn",) if clock else ())
    op.execute("DROP TRIGGER analytics_game_source_update")
    ledger.trigger(
        "game_source",
        "UPDATE",
        ledger.touch("NEW.game_id"),
        when=f"({ledger.changed(source_fields)}) AND "
        "EXISTS (SELECT 1 FROM game WHERE primary_source_id = NEW.id)",
        fields=source_fields,
    )
    table = "game_move"
    fields = ledger.INPUT_FIELDS[table] + (("clock_remaining_ms",) if clock else ())
    new, old = "NEW.game_id", "OLD.game_id"
    op.execute("DROP TRIGGER analytics_game_move_update")
    ledger.trigger(
        table,
        "UPDATE",
        ledger.touch(new) + ledger.touch(f"CASE WHEN {old} <> {new} THEN {old} END"),
        when=ledger.changed(fields),
        fields=fields,
    )


def upgrade() -> None:
    replace_triggers(True)


def downgrade() -> None:
    replace_triggers(False)
