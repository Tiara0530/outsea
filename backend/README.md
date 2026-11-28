# backend/ —— 成员1 · 组长 · 后端（正式版）

> 职责：定架构、供需数据模型、API、鉴权、匹配编排、意向单、私信、支付状态。
> 接口契约见 `docs/03-接口规范.md`；部署见 `deploy/README.md`。

## 技术栈（已落地）

| 层 | 选型 |
|----|------|
| Web 框架 | FastAPI + Uvicorn（Pydantic v2 入参校验） |
| 持久化 | SQLAlchemy 2.0 ORM；默认 SQLite，生产可切 PostgreSQL（`OUTSEA_DATABASE_URL`） |
| 鉴权 | JWT（PyJWT）+ scrypt 密码哈希；httpOnly Cookie，兼容 Bearer |
| 测试 | pytest + httpx（44 项）+ `scripts/smoke.py` 端到端冒烟 |
| 匹配引擎 | `app/engine.py` 纯函数（算法与初始版逐行一致），`matching.py` 为兼容层 |

## 目录结构

```
backend/
├── main.py              # CLI 入口：默认起服务；--demo/--seed/--reset
├── matching.py          # 兼容层：re-export app/engine.py（docs 仍引用此路径）
├── data.py              # 兼容层：re-export app/demo.py（演示数据）
├── requirements.txt
├── pytest.ini
├── app/
│   ├── main.py          # create_app：路由装配、CORS、静态前端、 lifespan
│   ├── config.py        # pydantic-settings（OUTSEA_* 环境变量）
│   ├── db.py            # Engine/Session（SQLite PRAGMA foreign_keys）
│   ├── models.py        # users/demands/supplies/connections(+items)/conversations/messages
│   ├── schemas.py       # 请求体校验（camelCase 别名）
│   ├── security.py      # scrypt 哈希 + JWT + Cookie
│   ├── deps.py          # get_db / get_current_user / 角色守卫
│   ├── envelope.py      # {code,message,requestId,data} 外壳 + 异常映射
│   ├── serializers.py   # ORM -> 契约 JSON
│   ├── seed.py          # 演示数据播种 / 重置
│   ├── demo.py          # 演示用户、需求、供给
│   ├── engine.py        # 匹配算法
│   └── routers/         # health/auth/demands/supplies/match/connections/conversations
├── tests/               # pytest：鉴权、隔离、契约外壳、幂等、快照、私信
└── scripts/smoke.py     # 起服务后跑完整演示主线
```

## 运行方式

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate           # Windows；macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python main.py --demo            # 离线匹配演示（不启动服务、不依赖 DB）
python main.py --reset           # 清空数据库并重建演示数据
python main.py --seed            # 幂等补齐演示数据
python main.py                   # 启动 API：0.0.0.0:8000（/api/docs 可看 OpenAPI）
python main.py --host 127.0.0.1 --port 8080
```

### 环境变量（全部可选，前缀 `OUTSEA_`）

| 变量 | 默认 | 说明 |
|------|------|------|
| `OUTSEA_DATABASE_URL` | `sqlite:///backend/outsea.db` | 生产：`postgresql+psycopg://user:pass@host/db` |
| `OUTSEA_JWT_SECRET` | dev 占位串 | **生产必须覆盖**（≥32 字节） |
| `OUTSEA_TOKEN_EXPIRE_MINUTES` | `10080` | 会话有效期（7 天） |
| `OUTSEA_STATIC_DIR` | `frontend/dist` | 存在时由 API 托管 SPA |
| `OUTSEA_CORS_ORIGINS` | `["http://127.0.0.1:5173","http://localhost:5173"]` | JSON 数组 |
| `OUTSEA_SEED_ON_STARTUP` | `true` | 首次启动自动播种 |

## 接口清单（共 23 个，详见 docs/03 §3）

`GET /health` · `POST /auth/register|login|logout` · `GET /auth/me` ·
`GET/POST /demands`、`GET/PUT /demands/{id}` ·
`GET/POST /supplies`、`GET/PUT/DELETE /supplies/{id}` ·
`GET /match/{demandId}` ·
`GET/POST /connections`、`GET /connections/{id}`、`POST /connections/{id}/pay` ·
`GET /conversations`、`GET/POST /conversations/{id}/messages`、`POST /conversations/{id}/read`

关键规则：
- 统一外壳 `{code, message, requestId, data}`，**业务错误仍返回 HTTP 200**，只判 `code`。
- 身份以 token 为准；`buyerId`/`supplierId` 请求体传了也会被忽略。
- 意向单幂等（同需求 + 同供给集合返回已有单）；建单写价格快照，供应商改价不影响历史单。
- 重复支付返回 `40902`；非当事人访问返回 `40301`。

## 测试与验收

```bash
cd backend
python -m pytest                 # 44 项，全绿
python main.py --reset           # 干净演示数据
# 另开终端起服务后：
python scripts/smoke.py http://127.0.0.1:8000   # 期望打印 SMOKE OK
```

- [x] 发布需求、上架供给、匹配、建立连接 四个核心能力可用
- [x] 鉴权、角色隔离、意向单价格快照/幂等/支付、私信落库
- [x] 统一响应格式 + 错误码（40001/40101/40301/40401/40901/40902/50001）
- [x] 数据持久化，重启不丢
- [x] pytest 44 项 + 端到端 smoke 通过

## 约定

改接口的顺序：**先改 `docs/03` → 再改 `app/routers` + 测试 → 通知前端**。只改代码不改文档，下一轮联调一定对不上。
