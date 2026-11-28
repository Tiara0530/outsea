"""Outsea 客商对接智能系统 —— 后端入口（FastAPI + SQLAlchemy 正式版）。

用法：
    python main.py                 # 启动 API 服务（默认 0.0.0.0:8000）
    python main.py --demo          # 离线匹配演示（不启动服务，不需要数据库）
    python main.py --seed          # 初始化/补齐演示数据
    python main.py --reset         # 清空数据库并重建演示数据
    python main.py --host 127.0.0.1 --port 9000
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


def run_demo() -> None:
    """离线跑一遍演示主线：不需要起服务、不写数据库。"""
    import data as sample_data
    import matching

    demand = sample_data.demo_demand()
    supplies = [dict(item) for item in sample_data.SUPPLIES]
    result = matching.match(demand, supplies)

    print("=" * 64)
    print(
        "需求：",
        demand["product"],
        "x",
        demand["quantity"],
        " 预算",
        demand["budget"],
        " 交期",
        demand["deadline"],
    )
    print("推荐组合（每类最优）:", result["recommendedGroup"])
    print("-" * 64)
    for cat, items in result["matches_by_category"].items():
        print("[" + cat + "]")
        for item in items:
            supply = item["supply"]
            print(
                "  %s(%s) 得分=%s 单价=%s 交期=%s天 MOQ=%s"
                % (
                    supply["supplierId"],
                    supply["id"],
                    item["score"],
                    supply["price"],
                    supply["leadTime"],
                    supply["moq"],
                )
            )
            print(
                "    维度="
                + json.dumps(item["dimensions"], ensure_ascii=False)
                + " 理由="
                + json.dumps(item["reasons"], ensure_ascii=False)
            )
    print("-" * 64)
    pick = ["S001", "S002", "S005"]  # a(主板), b(显卡), e(内存)
    print("甲勾选供应：a(S001 主板), b(S002 显卡), e(S005 内存)")
    connection = {"id": "C001", "demandId": "D001", "supplyIds": pick, "status": "connected"}
    print("生成意向单:", json.dumps(connection, ensure_ascii=False))
    print("=" * 64)


def run_server(host: str | None = None, port: int | None = None) -> None:
    import uvicorn

    from app.config import get_settings
    from app.main import create_app

    settings = get_settings()
    bind_host = host or settings.host
    bind_port = port or settings.port
    app = create_app(settings)
    shown_host = "127.0.0.1" if bind_host in {"0.0.0.0", "::"} else bind_host
    print(
        "Outsea API running at http://%s:%d/api/v1/health (docs: /api/docs)"
        % (shown_host, bind_port),
        flush=True,
    )
    uvicorn.run(app, host=bind_host, port=bind_port, log_level="info")


def run_seed(reset: bool) -> None:
    from app.config import get_settings
    from app.db import Database
    from app.seed import reset_database, seed_if_empty

    settings = get_settings()
    database = Database(settings.database_url)
    if reset:
        stats = reset_database(database)
    else:
        database.create_all()
        with database.session() as session:
            stats = seed_if_empty(session)
    print(json.dumps(stats, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="Outsea 客商对接智能系统后端")
    parser.add_argument("--demo", action="store_true", help="离线匹配演示")
    parser.add_argument("--seed", action="store_true", help="初始化演示数据")
    parser.add_argument("--reset", action="store_true", help="清空并重建演示数据")
    parser.add_argument("--host", default=None, help="监听地址")
    parser.add_argument("--port", type=int, default=None, help="监听端口")
    args = parser.parse_args()

    if args.demo:
        run_demo()
        return
    if args.reset:
        run_seed(reset=True)
        return
    if args.seed:
        run_seed(reset=False)
        return
    run_server(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
