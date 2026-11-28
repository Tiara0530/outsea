"""兼容层：匹配算法已迁到 app/engine.py。

保留本文件的导入路径，因为 docs/03 §5 与 `python main.py --demo` 仍按
`backend/matching.py` 引用；算法本身与初始版逐行一致。
"""

from app.engine import (  # noqa: F401
    WEIGHTS,
    _compatible,
    _days_until,
    _normalize_higher_is_better,
    _raw,
    _reasons,
    match,
)
