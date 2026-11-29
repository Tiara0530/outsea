"""数据库连接与会话管理。"""

from __future__ import annotations

from sqlalchemy import create_engine, event, insert, literal, select
from sqlalchemy.orm import sessionmaker

from .models import Base, Supply, SupplyPrice, utcnow


class Database:
    def __init__(self, url: str):
        kwargs: dict = {"future": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        else:
            kwargs["pool_pre_ping"] = True
        self.url = url
        self.engine = create_engine(url, **kwargs)

        if url.startswith("sqlite"):

            @event.listens_for(self.engine, "connect")
            def _set_sqlite_pragma(dbapi_connection, _record):  # pragma: no cover - 驱动回调
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        self.session_factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False, future=True
        )

    def create_all(self) -> None:
        Base.metadata.create_all(self.engine)
        # Existing installations start history at the time we observe the current price.
        baseline = select(Supply.id, literal(1), Supply.price, literal(utcnow())).where(
            ~select(SupplyPrice.supply_id).where(SupplyPrice.supply_id == Supply.id).exists()
        )
        with self.engine.begin() as conn:
            if self.engine.dialect.name == "sqlite":
                from sqlalchemy.dialects.sqlite import insert as insert_history
            elif self.engine.dialect.name == "postgresql":
                from sqlalchemy.dialects.postgresql import insert as insert_history
            else:
                insert_history = insert
            statement = insert_history(SupplyPrice).from_select(
                ["supply_id", "revision", "price", "recorded_at"], baseline
            )
            if self.engine.dialect.name in {"sqlite", "postgresql"}:
                statement = statement.on_conflict_do_nothing()
            conn.execute(statement)

    def drop_all(self) -> None:
        Base.metadata.drop_all(self.engine)

    def session(self):
        return self.session_factory()

    def dispose(self) -> None:
        self.engine.dispose()
