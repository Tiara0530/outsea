"""健康检查：只证明进程与数据库活着；LLM 未接入时明确标注 disabled。"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import Settings
from ..deps import get_db, get_settings
from ..envelope import ok
from ..models import Connection, Demand, Supply, User

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    db.execute(text("SELECT 1"))

    def count(model) -> int:
        return int(db.scalar(select(func.count()).select_from(model)) or 0)

    return ok(
        {
            "status": "up",
            "commit": os.environ.get("RENDER_GIT_COMMIT"),
            "demands": count(Demand),
            "supplies": count(Supply),
            "users": count(User),
            "connections": count(Connection),
            "dependencies": {"database": "up", "llm": "configured" if settings.deepseek_api_key else "disabled"},
        }
    )
