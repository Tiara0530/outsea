"""Outsea 后端应用包（FastAPI + SQLAlchemy 正式版）。"""

__all__ = ["create_app"]


def create_app(*args, **kwargs):  # pragma: no cover - 兼容 from app import create_app
    from .main import create_app as _create_app

    return _create_app(*args, **kwargs)
