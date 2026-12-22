from alembic import command
from alembic.config import Config
from sqlalchemy import CheckConstraint, Engine, inspect

from app.models import Base


def test_models_and_migrations_agree(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)  # raises when autogenerate would produce a change


def test_required_tables_exist(engine: Engine) -> None:
    required = {
        "users", "user_profiles", "addresses", "restaurants", "dishes", "carts", "cart_items",
        "orders", "order_items", "order_confirmations", "conversations", "messages",
        "user_preferences",
    }  # fmt: skip
    assert required <= set(inspect(engine).get_table_names())


def test_check_constraints_match_the_models(engine: Engine) -> None:
    """Autogenerate ignores check constraints, so compare them by name."""
    for table in Base.metadata.sorted_tables:
        declared = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
        stored = {c["name"] for c in inspect(engine).get_check_constraints(table.name)}
        assert stored == declared, table.name


def test_migration_is_reversible(alembic_config: Config, engine: Engine) -> None:
    """Runs in its own schema, so the seeded tables are untouched."""
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory
    from sqlalchemy import text

    newest_first = [r.module for r in ScriptDirectory.from_config(alembic_config).walk_revisions()]
    names = {"target_metadata": Base.metadata}  # so that constraints are named as in real runs
    with engine.connect() as conn, conn.begin() as transaction:
        conn.execute(text("CREATE SCHEMA scratch"))
        conn.execute(text("SET LOCAL search_path TO scratch"))
        with Operations.context(MigrationContext.configure(conn, opts=names)):
            for module in reversed(newest_first):
                module.upgrade()
            assert "orders" in inspect(conn).get_table_names(schema="scratch")
            for module in newest_first:
                module.downgrade()
        assert inspect(conn).get_table_names(schema="scratch") == []
        transaction.rollback()
