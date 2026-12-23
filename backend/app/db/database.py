from collections.abc import AsyncGenerator
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    pass


def _configure_sqlite(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


def create_engine_and_session(database_url: str | None = None) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    url = database_url or settings.DATABASE_URL
    eng = create_async_engine(
        url,
        echo=False,
        future=True,
        connect_args={"check_same_thread": False},
    )
    event.listen(eng.sync_engine, "connect", _configure_sqlite)
    session_factory = async_sessionmaker(eng, class_=AsyncSession, expire_on_commit=False)
    return eng, session_factory


engine, AsyncSessionLocal = create_engine_and_session()


_SIGNAL_EXTRA_COLUMNS = [
    ("bus_type", "VARCHAR(24) NOT NULL DEFAULT 'HARDWIRED'"),
    ("bus_master", "VARCHAR(120) NOT NULL DEFAULT ''"),
    ("bus_node_address", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("bus_port_bit", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("device_model", "VARCHAR(160) NOT NULL DEFAULT ''"),
    ("is_safety", "BOOLEAN NOT NULL DEFAULT 0"),
    ("plc_ref", "VARCHAR(80) NOT NULL DEFAULT ''"),
]


_PLC_CONN_EXTRA_COLUMNS = [
    ("username", "VARCHAR(150) NOT NULL DEFAULT ''"),
    ("password", "VARCHAR(255) NOT NULL DEFAULT ''"),
]

_DRIVE_EXTRA_COLUMNS = [
    ("rated_current_a", "REAL"),
    ("measured_current_a", "REAL"),
    ("rotation_status", "VARCHAR(16) NOT NULL DEFAULT 'PENDING'"),
    ("brake_ok", "BOOLEAN"),
    ("thermal_ok", "BOOLEAN"),
    ("motor_notes", "TEXT NOT NULL DEFAULT ''"),
]


async def init_db(target_engine: AsyncEngine | None = None) -> None:
    # Ensure models are imported so metadata is populated.
    from app.db import models  # noqa: F401

    eng = target_engine or engine
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        res = await conn.execute(text("PRAGMA table_info(signals)"))
        existing_cols = {row[1] for row in res.fetchall()}
        for col_name, col_def in _SIGNAL_EXTRA_COLUMNS:
            if col_name not in existing_cols:
                await conn.execute(text(f"ALTER TABLE signals ADD COLUMN {col_name} {col_def}"))
        res_conn = await conn.execute(text("PRAGMA table_info(plc_connections)"))
        existing_conn_cols = {row[1] for row in res_conn.fetchall()}
        for col_name, col_def in _PLC_CONN_EXTRA_COLUMNS:
            if col_name not in existing_conn_cols:
                await conn.execute(text(f"ALTER TABLE plc_connections ADD COLUMN {col_name} {col_def}"))
        for tbl in ("actuators", "drive_assets"):
            res_tbl = await conn.execute(text(f"PRAGMA table_info({tbl})"))
            tbl_cols = {row[1] for row in res_tbl.fetchall()}
            if "plc_ref" not in tbl_cols:
                await conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN plc_ref VARCHAR(80) NOT NULL DEFAULT ''"))
        res_drv = await conn.execute(text("PRAGMA table_info(drive_assets)"))
        drv_cols = {row[1] for row in res_drv.fetchall()}
        for col_name, col_def in _DRIVE_EXTRA_COLUMNS:
            if col_name not in drv_cols:
                await conn.execute(text(f"ALTER TABLE drive_assets ADD COLUMN {col_name} {col_def}"))


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
