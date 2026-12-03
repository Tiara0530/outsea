"""Validated factory directory. Sample capabilities are kept separate from live records."""

import json
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import PROJECT_DIR, Settings
from .models import User

Role = Literal["oem", "manufacturer", "manufacturing_service", "distributor"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Capability(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    account: Label | None = None
    name: Label
    industry: Label
    products: list[Label] = Field(min_length=1, max_length=20)
    processes: list[Label] = Field(min_length=1, max_length=20)
    role: Role
    unit: Label
    moq: int | None = Field(default=None, ge=1)
    sampleDays: int | None = Field(default=None, ge=1)
    capacity: Label | None = None
    source: Label
    sourceUrl: HttpUrl | None = None
    sourceDate: date | None = None


class Catalog(BaseModel):
    version: Label
    capabilities: list[Capability] = Field(max_length=500)


DEMO_ROWS = (
    ("pc-a", "a", "整机组装 A 厂", "电脑与电子", "贴牌台式机", ["公模组装", "整机测试", "贴牌包装"], "oem", "台", 100, 10),
    ("pc-b", "b", "整机设计 B 厂", "电脑与电子", "贴牌台式机", ["结构设计", "工程样机", "整机组装"], "oem", "台", 300, 14),
    ("cpu-c", "c", "CPU 供货 C 商", "电脑与电子", "CPU", ["现货供应"], "distributor", "件", 10, None),
    ("cpu-d", "c2", "CPU 供货 D 商", "电脑与电子", "CPU", ["现货供应"], "distributor", "件", 10, None),
    ("apparel-a", "a", "成衣制造 A 厂", "纺织服装", "连帽衫", ["样衣打版", "来料加工"], "manufacturer", "件", 300, 7),
    ("apparel-b", "b", "成衣制造 B 厂", "纺织服装", "连帽衫", ["面料采购", "裁剪缝制"], "manufacturer", "件", 500, 12),
    ("metal-a", "a", "铝件试制 A 厂", "工业加工", "铝制外壳", ["CNC 加工", "阳极氧化"], "manufacturer", "件", 20, 12),
    ("metal-b", "b", "铝件加工 B 厂", "工业加工", "铝制外壳", ["CNC 加工", "喷砂"], "manufacturer", "件", 50, 14),
    ("pack-a", "a", "纸品制造 A 厂", "包装", "礼盒", ["纸盒模切", "印刷"], "manufacturer", "套", 200, 8),
    ("pack-b", "b", "包装制造 B 厂", "包装", "礼盒", ["纸盒成型", "内托配套"], "manufacturer", "套", 300, 10),
)


def load_catalog(settings: Settings) -> tuple[Catalog, bool]:
    if settings.factory_catalog_path:
        raw = json.loads(settings.factory_catalog_path.read_text(encoding="utf-8"))
        catalog = Catalog.model_validate(raw)
        if len({item.id for item in catalog.capabilities}) != len(catalog.capabilities):
            raise ValueError("Duplicate capability IDs in factory catalog")
        if any(item.sourceDate is None for item in catalog.capabilities):
            raise ValueError("Live factory capabilities require a source date")
        return catalog, False

    rows = DEMO_ROWS if settings.seed_on_startup else ()
    return Catalog(version="demo-1", capabilities=[
        Capability(id=id_, account=account, name=name, industry=industry, products=[product],
                   processes=processes, role=role, unit=unit, moq=moq, sampleDays=days,
                   source="OUTSEA 虚构联调样例，参数仅供流程演示")
        for id_, account, name, industry, product, processes, role, unit, moq, days in rows
    ]), True


def public_catalog(settings: Settings) -> Catalog:
    build = Path(settings.static_dir) / "demo" / "factory-directory.json"
    source = PROJECT_DIR / "frontend" / "public" / "demo" / "factory-directory.json"
    path = build if build.is_file() else source
    if not path.exists():
        return Catalog(version="public", capabilities=[])
    return Catalog.model_validate_json(path.read_bytes())


def available_capabilities(db: Session, catalog: Catalog, demo: bool) -> list[tuple[dict, str | None]]:
    accounts = [item.account for item in catalog.capabilities if item.account]
    accounts_to_users = {user.account: user.id for user in db.scalars(
        select(User).where(User.role == "supplier", User.account.in_(accounts))
    )} if accounts else {}
    return [
        ({**item.model_dump(mode="json", exclude={"account"}), "demo": demo, "catalogVersion": catalog.version,
          "canInquire": item.account in accounts_to_users}, accounts_to_users.get(item.account))
        for item in catalog.capabilities if not demo or item.account in accounts_to_users
    ]


def directory(db: Session, settings: Settings) -> list[tuple[dict, str | None]]:
    catalog, demo = load_catalog(settings)
    records = available_capabilities(db, catalog, demo)
    if not settings.factory_catalog_path:
        records.extend(available_capabilities(db, public_catalog(settings), False))
    return records
