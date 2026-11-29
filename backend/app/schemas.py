"""请求体模型：字段名保持前端的 camelCase 契约。"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _Aliased(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True, str_strip_whitespace=True)


class RegisterRequest(_Aliased):
    account: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    password: str = Field(min_length=6, max_length=128)
    name: str = Field(default="", max_length=128)
    role: Literal["buyer", "supplier"] = "buyer"
    detail: str = Field(default="", max_length=255)


class LoginRequest(_Aliased):
    account: str
    password: str


class DemandCreate(_Aliased):
    id: str | None = Field(default=None, max_length=32)
    product: str = Field(default="", max_length=128)
    components: dict[str, str]
    quantity: int = Field(default=1, ge=1)
    delivery_address: str = Field(default="", alias="deliveryAddress", max_length=255)
    budget: float = Field(default=0, ge=0)
    deadline: str = Field(default="", max_length=32)

    @field_validator("components")
    @classmethod
    def _components_not_empty(cls, value: dict[str, str]) -> dict[str, str]:
        if not value:
            raise ValueError("components must not be empty")
        return value


class DemandUpdate(_Aliased):
    product: str | None = Field(default=None, max_length=128)
    components: dict[str, str] | None = None
    quantity: int | None = Field(default=None, ge=1)
    delivery_address: str | None = Field(default=None, alias="deliveryAddress", max_length=255)
    budget: float | None = Field(default=None, ge=0)
    deadline: str | None = Field(default=None, max_length=32)

    @field_validator("components")
    @classmethod
    def _components_not_empty(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is not None and not value:
            raise ValueError("components must not be empty")
        return value


class SupplyCreate(_Aliased):
    category: str = Field(min_length=1, max_length=64)
    specs: str = Field(min_length=1)
    origin: str = Field(default="", max_length=128)
    price: float = Field(default=0, ge=0)
    moq: int = Field(default=0, ge=0)
    stock: int = Field(default=0, ge=0)
    lead_time: int = Field(default=0, alias="leadTime", ge=0)
    attributes: dict | None = None


class SupplyUpdate(_Aliased):
    category: str | None = Field(default=None, min_length=1, max_length=64)
    specs: str | None = Field(default=None, min_length=1)
    origin: str | None = Field(default=None, max_length=128)
    price: float | None = Field(default=None, ge=0)
    moq: int | None = Field(default=None, ge=0)
    stock: int | None = Field(default=None, ge=0)
    lead_time: int | None = Field(default=None, alias="leadTime", ge=0)
    attributes: dict | None = None


class ConnectionCreate(_Aliased):
    demand_id: str = Field(alias="demandId")
    supply_ids: list[str] = Field(alias="supplyIds", min_length=1)
    unit_prices: dict[str, Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]] | None = Field(
        default=None, alias="unitPrices"
    )
    quantities: dict[str, Annotated[int, Field(strict=True, gt=0)]] | None = None
    skipped_categories: list[str] = Field(default_factory=list, alias="skippedCategories")

    @field_validator("supply_ids")
    @classmethod
    def _dedupe_supply_ids(cls, value: list[str]) -> list[str]:
        seen: list[str] = []
        for item in value:
            if not item:
                raise ValueError("supplyIds must not contain empty ids")
            if item not in seen:
                seen.append(item)
        return seen


class PayRequest(_Aliased):
    method: Literal["支付宝", "微信支付", "对公转账"] = "支付宝"


class MessageCreate(_Aliased):
    text: str = Field(min_length=1, max_length=2000)
