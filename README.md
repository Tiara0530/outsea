# OUTSEA · 出海企业生产对接平台

[一键部署比赛体验站](https://render.com/deploy?repo=https://github.com/Tiara0530/outsea)

登录 Render，选择本仓库并将本机解锁文件的内容填入 `OUTSEA_DEEPSEEK_UNLOCK_KEY`。私有仓库需要仓库管理员授予 Render 读取权限。要使用知乎站内接口，可在服务的 Environment 里添加 `OUTSEA_ZHIHU_ACCESS_SECRET`；仅配置 DeepSeek 也可检索网页索引中的知乎资料。免费实例的 SQLite 演示记录可能在重启或重新部署后清空，访客的询价清单保存在自己的浏览器中。

[![CI](https://github.com/Tiara0530/outsea/actions/workflows/ci.yml/badge.svg)](https://github.com/Tiara0530/outsea/actions/workflows/ci.yml)

> 知乎黑客松 S3 · 湾区共创季 —— 方向 3「出海新航路」
> 供需双方发布需求/上架资源，AI 按成本、利润、效率、兼容性匹配最合适的客商，并撮合建立连接。

> **阅读注解**
> - 本文件是五人团队的总览，不是操作手册：接口细节看 `docs/03-接口规范.md`，部署看 `deploy/README.md`。
> - 术语注解：需求方 = 买家（演示中的「甲」）；供给方 = 供应商（a~f）；客商 = 供需双方的统称；撮合 = 匹配推荐 + 建立连接（生成意向单）。
> - 状态：**正式版已落地**——FastAPI + 持久化 + 鉴权 + 意向单 + 私信 + 模拟支付，前后端真实联通。

---

## 一句话定位

OUTSEA 面向需要开发海外产品的企业，帮助团队找到能打样、代工、组装或供应关键部件的厂商，比较制造方案并发起合作询价。全项目适用[产品原则](AGENTS.md)；下一版功能与验收见[企业找厂方案](docs/08-采购工作台改版方案.md)。

> 注解：现有部件供给演示链路是 **登录 → 发布需求 → 上架供给 → AI 匹配打分 → 勾选 → 建立连接（意向单）→ 私信 → 支付**。匹配结果只是建议，**建立连接才算撮合完成**。

## 三大核心功能（对应赛道关键词）

| 功能 | 关键词 | 说明 |
|------|--------|------|
| 📝 需求发布 | 对外贸易 | 需求方发布：产品、规格、数量、收货地、预算、交期 |
| 📦 供给上架 | 对外贸易 | 供给方上架：资源/商品、规格、发货地、价格、MOQ、库存、交期 |
| 🤝 AI 匹配撮合 | 跨境协作 | 按成本/利润/效率/兼容性打分排序，推荐组合，建立连接（意向单） |

> 注解：三件事分别对应 `POST /api/v1/demands`、`POST /api/v1/supplies`、`GET /api/v1/match/{demandId}` + `POST /api/v1/connections`；字段含义与示例见 `docs/03-接口规范.md` §2、§4。

## 演示主线

甲（需求方）登录 → 发布「100 台主机」需求 → 系统匹配出 a（主板）、b（显卡）、c（CPU）、d、e → 甲勾选 a、b、e（可整类暂不购入）→ 建立连接生成意向单 → 私信供应商 a → 去收银台完成模拟支付。

> 注解：每个品类都配了一个「兼容但更贵/更慢」的竞品（a2/b2/c2/d2/e2），用来演示「兼容 ≠ 最优」与「不兼容直接排除」；只勾 a、b、e 而不是全选，是为了说明需求方可以只对部分品类建单。

## 技术栈（正式版）

| 层 | 选型 |
|----|------|
| 前端 | React 18 + TypeScript + Vite 5（原生 fetch 封装，无额外运行时依赖） |
| 后端 | Python 3.10+ / FastAPI + Pydantic v2 + Uvicorn |
| 数据 | SQLAlchemy 2.0；默认 SQLite（`backend/outsea.db`），生产可切 PostgreSQL |
| 鉴权 | JWT（PyJWT）+ scrypt 密码哈希；httpOnly Cookie，兼容 `Authorization: Bearer` |
| 匹配引擎 | 规则引擎（`app/engine.py`，兼容性硬门槛 + 成本/利润/效率打分），LLM 为后续增强 |
| 私信 | REST + 客户端增量轮询（`seq` 游标），消息落库 |
| 支付 | 模拟收银台，支付状态与流水号落库（真实网关不在范围） |
| 测试 | pytest 44 项 + Vitest 23 项 + 端到端 `scripts/smoke.py` |
| 部署 | Docker 多阶段构建（Node 构建前端，Python 运行时托管 API + SPA）+ docker compose |

## 架构

```text
frontend（React + Vite，dev 时 /api 代理）
        │  REST /api/v1/*（Cookie 鉴权，统一 {code,message,requestId,data} 外壳）
backend（FastAPI）
        ├── routers/  需求 / 供给 / 匹配 / 意向单 / 私信 / 鉴权
        ├── engine.py 匹配打分（纯函数，可单测）
        └── SQLAlchemy → SQLite / PostgreSQL
```

## 目录结构（即各人工作区）

```
outsea/
├── README.md               ← 项目总览（本文件）
├── docs/                   ← 方案与规范（01方案 / 02分工 / 03接口 / 04提交 / 05日程 / 06产品设计）
├── backend/                ← 成员1：FastAPI + SQLAlchemy + 测试（app/、tests/、scripts/）
├── frontend/               ← 成员2：需求方端 + 供给方端 + 私信/收银台
├── ai-engine/              ← 成员3：匹配引擎（算法已内置 backend/app/engine.py）
├── data-pipeline/          ← 成员4：样例数据与评测（数据已内置 backend/app/demo.py）
├── deploy/                 ← 成员5：Dockerfile / compose / 验收清单
└── .github/                ← CODEOWNERS + Issue 模板
```

> 注解：`docs/` 六份文档编号就是推进顺序——01 定方案 → 02 定分工 → 03 定接口契约 → 04 定提交材料 → 05 定日程 → 06 固化产品设计。**改契约只改 03**，且改完必须同步前后端。

## 五人分工速览

| 成员 | 角色 | 工作区 |
|------|------|--------|
| 成员1 | 组长 · 后端 | `backend/` |
| 成员2 | 前端 | `frontend/` |
| 成员3 | AI 匹配引擎 | `ai-engine/`（算法在 `backend/app/engine.py`） |
| 成员4 | 数据/评测 | `data-pipeline/`（数据在 `backend/app/demo.py`） |
| 成员5 | 测试/部署/交付 | `deploy/` |

> 详细职责见 [docs/02-分工说明.md](docs/02-分工说明.md)；接口见 [docs/03-接口规范.md](docs/03-接口规范.md)；部署见 [deploy/README.md](deploy/README.md)。

## 快速开始

```bash
# 1) 后端
cd backend
python -m venv .venv && . .venv/Scripts/activate      # Windows；macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python main.py --reset        # 清空并重建演示数据
python main.py                # http://127.0.0.1:8000（/api/docs 看 OpenAPI）

# 2) 前端（另开终端）
cd frontend
npm install
npm run dev                   # http://127.0.0.1:5173
```

演示账号：`jia`（需求方）、`a`~`f`（供给方），密码统一 `123456`。

> 注解：不想起服务时，`python backend/main.py --demo` 可直接打印完整匹配结果 + 「甲勾选 a,b,e 生成意向单」，适合截图和录视频。数据落在 `backend/outsea.db`，重启不丢；`--reset` 可回到干净演示状态。

## 质量与验收

```bash
cd backend && python -m pytest                     # 44 项，全绿
cd frontend && npm test && npm run typecheck && npm run build   # 23 项 + 类型检查 + 构建
python backend/scripts/smoke.py http://127.0.0.1:8000           # 端到端冒烟，打印 SMOKE OK
```

> 注解：推送到 GitHub 后，`CI` 工作流（`.github/workflows/ci.yml`）会在每次 push / PR 自动执行同样的校验：后端 pytest + `--demo` 算法回归 + 起服务跑 smoke，前端 vitest + typecheck + build。

## 提交与验收

见 [docs/04-提交指南.md](docs/04-提交指南.md)。核心：**发布/上架 + 匹配推荐 + 建立连接 在一个应用里跑通，Demo 视频 + 材料齐全，按时提交。**

> 注解：验收口径是「同一个应用里由真人点通 登录 → 发布 → 匹配 → 建连 → 私信 → 支付」，不是「代码写完」；文档与实际不一致（接口路径、字段名对不上）按不通过处理，所以接口一改就要同步 `docs/03`。
