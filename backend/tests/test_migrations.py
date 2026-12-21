from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect


def test_models_and_migrations_agree(engine: Engine, alembic_config: Config) -> None:
    command.check(alembic_config)  # raises when autogenerate would produce a change


def test_required_tables_exist(engine: Engine) -> None:
    required = {
        "users", "user_profiles", "addresses", "restaurants", "dishes", "carts", "cart_items",
        "orders", "order_items", "order_confirmations", "conversations", "messages",
        "user_preferences",
    }  # fmt: skip
    assert required <= set(inspect(engine).get_table_names())


def test_migration_is_reversible(alembic_config: Config, engine: Engine) -> None:
    """Runs in its own schema, so the seeded tables are untouched."""
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory
    from sqlalchemy import text

    module = ScriptDirectory.from_config(alembic_config).get_revision("0001").module
    with engine.connect() as conn, conn.begin() as transaction:
        conn.execute(text("CREATE SCHEMA scratch"))
        conn.execute(text("SET LOCAL search_path TO scratch"))
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
            assert "orders" in inspect(conn).get_table_names(schema="scratch")
            module.downgrade()
        assert inspect(conn).get_table_names(schema="scratch") == []
        transaction.rollback()
