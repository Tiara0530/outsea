"""演示数据初始化：用户（统一密码 123456）、需求 D001、10 条供给。"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import Database
from .demo import DEMO_PASSWORD, DEMO_USERS, SUPPLIES, demo_demand
from .models import Demand, Supply, SupplyPrice, User, money
from .security import hash_password


def seed(db: Session, *, force: bool = False) -> dict:
    if not force and db.scalar(select(func.count()).select_from(User)):
        return {
            "seeded": False,
            "users": int(db.scalar(select(func.count()).select_from(User)) or 0),
            "demands": int(db.scalar(select(func.count()).select_from(Demand)) or 0),
            "supplies": int(db.scalar(select(func.count()).select_from(Supply)) or 0),
        }

    # 演示账号统一密码，复用同一哈希即可（正式账号走 /auth/register 独立加盐）。
    shared_hash = hash_password(DEMO_PASSWORD)
    for item in DEMO_USERS:
        db.add(
            User(
                id=item["id"],
                account=item["account"],
                name=item["name"],
                role=item["role"],
                detail=item["detail"],
                password_hash=shared_hash,
            )
        )
    db.flush()  # 先落用户，满足 demands/supplies 的外键

    demand = demo_demand()
    db.add(
        Demand(
            id=demand["id"],
            buyer_id=demand["buyerId"],
            product=demand["product"],
            components=demand["components"],
            quantity=demand["quantity"],
            delivery_address=demand["deliveryAddress"],
            budget=money(demand["budget"]),
            deadline=demand["deadline"],
        )
    )
    db.flush()

    for item in SUPPLIES:
        db.add(
            Supply(
                id=item["id"],
                supplier_id=item["supplierId"],
                category=item["category"],
                specs=item["specs"],
                origin=item["origin"],
                price=money(item["price"]),
                moq=item["moq"],
                stock=item["stock"],
                lead_time=item["leadTime"],
            )
        )

    db.flush()
    db.add_all(SupplyPrice(supply_id=item["id"], revision=1, price=money(item["price"])) for item in SUPPLIES)
    db.commit()
    return {
        "seeded": True,
        "users": len(DEMO_USERS),
        "demands": 1,
        "supplies": len(SUPPLIES),
    }


def seed_if_empty(db: Session) -> dict:
    return seed(db)


def reset_database(database: Database) -> dict:
    database.drop_all()
    database.create_all()
    with database.session() as session:
        return seed(session, force=True)
