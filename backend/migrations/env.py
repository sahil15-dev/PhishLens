"""Apply migrations inside the backend's serialized startup transaction."""

from alembic import context
from sqlalchemy import Connection


def migrate() -> None:
    connection = context.config.attributes.get("connection")
    if not isinstance(connection, Connection):
        raise RuntimeError("Migrations require an application-managed SQLite connection.")
    context.configure(connection=connection, transactional_ddl=True)
    with context.begin_transaction():
        context.run_migrations()


migrate()
