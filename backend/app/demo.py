"""演示样例数据（供 seed 与离线 demo 共用）。"""

from datetime import date, timedelta

DEMO_PASSWORD = "123456"

DEMO_USERS = [
    {"id": "jia", "account": "jia", "name": "远航智能科技", "role": "buyer", "detail": "需求方 · 智能硬件品牌"},
    {"id": "a", "account": "a", "name": "深圳华芯源科技", "role": "supplier", "detail": "主板 · 深圳"},
    {"id": "b", "account": "b", "name": "东莞锐驰电子", "role": "supplier", "detail": "显卡 · 东莞"},
    {"id": "c", "account": "c", "name": "上海芯合微电子", "role": "supplier", "detail": "CPU · 上海"},
    {"id": "d", "account": "d", "name": "广州恒动电源", "role": "supplier", "detail": "电源 · 广州"},
    {"id": "e", "account": "e", "name": "深圳宏存科技", "role": "supplier", "detail": "内存 · 深圳"},
    {"id": "f", "account": "f", "name": "苏州芯联微电子", "role": "supplier", "detail": "CPU · 苏州"},
    # 竞品供给的归属方（演示登录列表不展示，但保证外键完整）
    {"id": "a2", "account": "a2", "name": "东莞联创电路", "role": "supplier", "detail": "主板 · 东莞"},
    {"id": "b2", "account": "b2", "name": "深圳鹏程显卡", "role": "supplier", "detail": "显卡 · 深圳"},
    {"id": "c2", "account": "c2", "name": "上海鼎芯电子", "role": "supplier", "detail": "CPU · 上海"},
    {"id": "d2", "account": "d2", "name": "广州粤能电源", "role": "supplier", "detail": "电源 · 广州"},
    {"id": "e2", "account": "e2", "name": "深圳深存科技", "role": "supplier", "detail": "内存 · 深圳"},
]

DEMAND_JIA = {
    "id": "D001",
    "buyerId": "jia",
    "product": "主机",
    "components": {
        "主板": "ATX",
        "显卡": "RTX 4060",
        "CPU": "LGA1700",
        "电源": "750W",
        "内存": "DDR5",
    },
    "quantity": 100,
    "deliveryAddress": "德国柏林",
    "budget": 50000,
    "deadline": "2026-12-20",
}

# 每个品类两条供给，让匹配引擎有真实的取舍。
SUPPLIES = [
    {"id": "S001", "supplierId": "a",  "category": "主板", "specs": "ATX B760",       "origin": "深圳", "price": 150, "moq": 50,  "stock": 300, "leadTime": 10},
    {"id": "S006", "supplierId": "a2", "category": "主板", "specs": "M-ATX B660",     "origin": "东莞", "price": 120, "moq": 50,  "stock": 200, "leadTime": 18},
    {"id": "S002", "supplierId": "b",  "category": "显卡", "specs": "RTX 4060 8G",    "origin": "东莞", "price": 280, "moq": 20,  "stock": 200, "leadTime": 8},
    {"id": "S007", "supplierId": "b2", "category": "显卡", "specs": "RTX 4070 12G",   "origin": "深圳", "price": 420, "moq": 20,  "stock": 100, "leadTime": 9},
    {"id": "S003", "supplierId": "c",  "category": "CPU",  "specs": "i7-13700 LGA1700", "origin": "上海", "price": 320, "moq": 10, "stock": 150, "leadTime": 12},
    {"id": "S008", "supplierId": "c2", "category": "CPU",  "specs": "i9-13900 LGA1700", "origin": "上海", "price": 480, "moq": 10, "stock": 80,  "leadTime": 10},
    {"id": "S004", "supplierId": "d",  "category": "电源", "specs": "750W 金牌",      "origin": "广州", "price": 60,  "moq": 100, "stock": 500, "leadTime": 6},
    {"id": "S009", "supplierId": "d2", "category": "电源", "specs": "650W 铜牌",      "origin": "广州", "price": 45,  "moq": 200, "stock": 600, "leadTime": 20},
    {"id": "S005", "supplierId": "e",  "category": "内存", "specs": "DDR5 32G",       "origin": "深圳", "price": 90,  "moq": 50,  "stock": 400, "leadTime": 7},
    {"id": "S010", "supplierId": "e2", "category": "内存", "specs": "DDR4 32G",       "origin": "深圳", "price": 70,  "moq": 100, "stock": 500, "leadTime": 25},
]


def demo_demand() -> dict:
    """演示用需求：交期动态生成，避免写死日期过期（docs/03 §4.4 的坑）。"""
    demand = dict(DEMAND_JIA)
    demand["components"] = dict(DEMAND_JIA["components"])
    demand["deadline"] = (date.today() + timedelta(days=21)).isoformat()
    return demand
