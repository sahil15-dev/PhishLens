"""SQLite scan storage and private local HMAC key management."""

import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import suppress
from datetime import UTC, datetime, time
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from alembic import command
from alembic.config import Config
from sqlalchemy import (
    URL,
    Column,
    Connection,
    Float,
    MetaData,
    String,
    Table,
    create_engine,
    delete,
    event,
    func,
    select,
)

from backend.schemas import HistoryEntry, HistoryPage, HistoryQuery

_KEY_BYTES = 32
_MIGRATION_LOCK = Lock()

scans = Table(
    "scan_history",
    MetaData(),
    Column("scan_id", String(36), primary_key=True),
    Column("url_id", String(64), nullable=False),
    Column("risk_score", Float, nullable=False),
    Column("risk_category", String(24), nullable=False),
    Column("model_version", String(128), nullable=False),
    Column("timestamp", String(32), nullable=False),
)


def load_hmac_key(path: Path) -> bytes:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False, prefix=".url-key-") as file:
            temporary = Path(file.name)
        try:
            temporary.write_bytes(secrets.token_bytes(_KEY_BYTES))
            # Publish a complete key without replacing a concurrent creator's key.
            with suppress(FileExistsError):
                os.link(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    with path.open("rb") as file:
        key = file.read(_KEY_BYTES + 1)
    if len(key) != _KEY_BYTES:
        raise ValueError("The local URL fingerprint key is invalid.")
    return key


def fingerprint(normalized_url: str, key: bytes) -> str:
    return hmac.new(key, normalized_url.encode("utf-8"), hashlib.sha256).hexdigest()


def _timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds")


class HistoryStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(
            URL.create("sqlite+pysqlite", database=str(path.resolve())),
            connect_args={"timeout": 5.0},
            hide_parameters=True,
        )

        @event.listens_for(self.engine, "connect")
        def configure_connection(db: sqlite3.Connection, record: object) -> None:
            db.isolation_level = None
            db.execute("PRAGMA secure_delete = ON")

        @event.listens_for(self.engine, "begin")
        def begin(connection: Connection) -> None:
            immediate = connection.get_execution_options().get("sqlite_immediate")
            connection.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")

        config = Config()
        config.set_main_option(
            "script_location", str(Path(__file__).with_name("migrations")).replace("%", "%%")
        )
        try:
            with (
                _MIGRATION_LOCK,
                self.engine.connect().execution_options(sqlite_immediate=True) as connection,
                connection.begin(),
            ):
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
        except Exception:
            self.engine.dispose()
            raise

    def close(self) -> None:
        self.engine.dispose()

    def add(self, record: HistoryEntry) -> None:
        values = record.model_dump(mode="json", exclude={"timestamp"})
        with self.engine.begin() as connection:
            connection.execute(
                scans.insert().values(**values, timestamp=_timestamp(record.timestamp))
            )

    def page(self, filters: HistoryQuery) -> HistoryPage:
        where = []
        if filters.risk_category is not None:
            where.append(scans.c.risk_category == filters.risk_category.value)
        if filters.start_date is not None:
            first = datetime.combine(filters.start_date, time.min, UTC)
            where.append(scans.c.timestamp >= _timestamp(first))
        if filters.end_date is not None:
            last = datetime.combine(filters.end_date, time.max, UTC)
            where.append(scans.c.timestamp <= _timestamp(last))

        rows = (
            select(scans)
            .where(*where)
            .order_by(scans.c.timestamp.desc(), scans.c.scan_id.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        count = select(func.count()).select_from(scans).where(*where)
        with self.engine.begin() as connection:
            total = connection.execute(count).scalar_one()
            items = [
                HistoryEntry.model_validate(row) for row in connection.execute(rows).mappings()
            ]
        return HistoryPage(items=items, total=total, page=filters.page, page_size=filters.page_size)

    def clear(self) -> int:
        with self.engine.begin() as connection:
            return connection.execute(delete(scans)).rowcount
