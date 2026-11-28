"""兼容层：演示数据已迁到 app/demo.py。

保留本文件的导入路径，因为 docs/03 §6、`python main.py --demo` 与既有脚本
仍按 `backend/data.py` 引用；数据内容未变。
"""

from app.demo import (  # noqa: F401
    DEMAND_JIA,
    DEMO_PASSWORD,
    DEMO_USERS,
    SUPPLIES,
    demo_demand,
)
