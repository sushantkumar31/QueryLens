"""Online migrations only. An explicit application database is required."""

import os

from alembic import context

from querylens.persistence import Base, Database

url = (
    context.config.get_main_option("sqlalchemy.url")
    or os.environ["QUERYLENS_DATABASE_URL"]
)
database = Database(url)
try:
    with database.engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
finally:
    database.close()
