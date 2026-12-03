# 匹配引擎实现说明（成员3 · ai-engine/）

本文件是 [`README.md`](README.md) 里成员3 职责的落地实现：**兼容性硬门槛 + 成本/利润/效率
三维打分 + 供应商组合推荐 + 每项匹配的理由 + 标准化 JSON**。算法是纯函数，不碰数据库、
不发网络请求，成员1 可以直接调用，成员2 直接渲染，成员4 可以拿来跑评测。

```
ai-engine/
├── ai_engine/
│   ├── engine.py         主流程：match_contract()（契约字段）/ match()（标准化输出）
│   ├── compatibility.py  兼容性硬门槛（单项门槛 + 组合交叉校验）
│   ├── normalize.py      规格 token 归一化与属性抽取（接口、板型、内存代、功率、显卡）
│   ├── scoring.py        三维打分与归一化，公式与接口规范 §5 一致
│   ├── combos.py         供应商组合推荐（四种意图、拆单、预算与交期取舍）
│   ├── reasons.py        理由文案、方案理由、待询问题（可选大模型润色）
│   ├── quote.py          任意分配的逐行报价复算与方案 A/B 比较
│   ├── contract.py       输出契约自检（联调与 CI 用）
│   ├── fixtures.py       演示数据快照（来自 backend/app/demo.py）
│   └── cli.py            python -m ai_engine 离线跑样例
├── integration/backend_engine.py   可直接替换 backend/app/engine.py 的接入层
├── samples/              五组真实跑出来的请求/响应样例
└── tests/                89 项 pytest（含 16 项与现有后端引擎的逐字段一致性比对）
```

## 跑起来

```bash
cd ai-engine
python -m pytest -q          # 仓库内 89 passed；引擎目录单独取出时 73 passed, 16 skipped
python -m ai_engine --demo                           # 演示主线：100 台主机
python -m ai_engine --demo --mode smart --validate    # 归一化 + 组合交叉兼容 + 契约自检
python -m ai_engine --input samples/request-full-pc.json --contract-only
python -m ai_engine --write-samples                   # 重新生成 samples/
```

无第三方依赖，Python 3.10+ 标准库即可；测试只需 pytest。

## 成员1 怎么接

最小改动（行为不变）：把 `integration/backend_engine.py` 复制成 `backend/app/engine.py`。
它保留了 `match`、`WEIGHTS` 以及 `backend/matching.py` 兼容层依赖的 `_compatible`、
`_days_until`、`_normalize_higher_is_better`、`_raw`、`_reasons`，并额外提供
`match_report()`。已验证：替换后 `backend` 的 51 项测试全部通过，`python main.py --demo`
输出与原版一致。

想要组合方案和理由时，在路由里改调用即可：

```python
from app.engine import match, match_report

data = match(demand, supplies)           # GET /api/v1/match/{demandId} 保持不变
report = match_report(demand, supplies)  # 新接口（如 sourcing-assistant）透传
```

匹配模式用环境变量 `OUTSEA_MATCH_MODE=strict|smart` 控制，默认 `strict`。
`OUTSEA_AI_ENGINE_PATH` 可指定引擎目录（部署时 ai-engine 不在仓库同级位置时用）。

## 输出契约

### 1. 契约字段（`match_contract` 与 `match` 都有，与接口规范 §4.4 完全相同）

| 字段 | 说明 |
|---|---|
| `matches_by_category` | 品类 → 匹配项数组；key 顺序跟随需求 `components`；兼容项按 `score` 降序、同分按 `price` 升序，被排除项排在最后 |
| `recommendedGroup` | 每个品类第一名且未被排除的供给 id；某品类全军覆没时不出现在数组里 |

匹配项在原有 `supply` / `score` / `dimensions` / `reasons` / `excluded` 之外**新增**了
几个键（老客户端忽略即可）：

| 新增字段 | 说明 |
|---|---|
| `supplyId` | 与 `supply.id` 相同，省一次取值 |
| `subtotal` | `单价 × 需求量`，便于直接显示本行金额 |
| `gaps` | 未满足条件的人话清单（交期、起订量、可供量） |
| `compatibility` | 判定依据：`rule`、`notes`（放宽依据）、`missing` 与 `gap`（被排除原因） |

### 2. 标准化输出（`match()` 额外返回）

| 字段 | 说明 |
|---|---|
| `engine` | `name` / `version` / `mode` / `weights` / `evaluatedAt` / `generatedAt`，便于评测与复现 |
| `status` | `ready` 可直接询价；`partial` 有候选但有待确认项；`needs_input` 必须先补条件 |
| `demand` | 本次打分用到的需求摘要（数量、预算、交期、品类顺序） |
| `plans` | 组合方案数组，首项为推荐方案，见下表 |
| `unmet` | 没有任何可用候选的品类：`category` / `required` / `reason` / `candidates` / `excludedSupplyIds` |
| `openQuestions` | 待向需求方或厂商确认的事项（已去重） |
| `explanations` | `byCategory[品类] = {text, source}` 与 `summary`；`source` 为 `template` 或 `llm` |

方案字段：

| 字段 | 说明 |
|---|---|
| `planId` / `label` / `intent` | `best-value` 综合最优、`lowest-cost` 货款最低、`fastest` 交期最短、`fewest-suppliers` 供应商最少 |
| `lines` | 逐行报价：`supplyId` / `supplierId` / `category` / `specs` / `unitPrice` / `quantity` / `subtotal` / `leadTime` / `moq` / `stock`；按需求品类顺序排列 |
| `quantities` / `unitPrices` / `supplyIds` / `skippedCategories` | 结构与 `POST /api/v1/connections` 的拆单入参一致，可直接提交建单 |
| `totalAmount` / `unitTotal` / `maxLeadTime` / `supplierCount` / `lineCount` | 合计货款、折合单台、最慢交期、供应商数、报价行数 |
| `withinBudget` / `budgetGap` | 是否在预算内与差额（不在预算内不会被静默忽略） |
| `shortfalls` / `moqExceptions` | 可供量缺口、起订量高于本次数量的行 |
| `compatibilityConflicts` / `unverified` / `adjustments` | 组合冲突、无法判定需确认的项、为配套而换件的记录 |
| `alsoSatisfies` / `savingsVsRecommended` / `leadTimeVsRecommended` / `isRecommended` | 与推荐方案的关系与差额 |
| `reasons` | 方案级理由短句，可直接作为方案卡标签 |

`contract.validate_result(result)` 做输出自检，返回空数组即合规；`assert_valid()` 不通过直接抛错，
可挂进 CI 或联调脚本。

## 算法

### 兼容性硬门槛

规格不匹配**直接排除**（`excluded=true`、`score=0`、`compatibility=0`），不靠扣分放过。

- `strict`（默认）：需求关键字的所有 token 必须出现在供给 `specs` 里，token 口径与
  现有后端逐字一致（转小写、按空白切分）。`M-ATX` 不满足 `ATX`，`DDR4` 不满足 `DDR5`，
  `650W` 不满足 `750W`，`AM5` 不满足 `LGA1700`。
- `smart`：先做 NFKC 归一、统一分隔符、合并被空格拆开的型号（`LGA 1700` → `LGA1700`、
  `RTX4060` → `RTX 4060`）、忽略品牌前缀，再按结构化属性补判：
  电源功率**向上兼容**（850W 满足 750W 要求，并在 `notes` 写明依据）；
  板型、接口、内存代仍是硬约束，不做任何向下放宽。
- **组合交叉校验**：整机组合里 CPU 接口与主板接口、内存代与主板支持代必须一致。
  主板常只写芯片组（`ATX B760`），引擎按收录的芯片组表推断接口与内存代；
  表里没有的型号不猜，列入 `unverified` 交由询价确认。

### 三维打分

```text
cost_raw   = price × quantity                     # 越低越好
profit_raw = cost_raw / (budget or 1)             # 占预算比例，越低利润空间越大
efficiency = ((交期满足 ? 1 : 0) + (起订量满足 ? 1 : 0)) / 2
score      = 0.45 × cost_n + 0.20 × profit_n + 0.35 × efficiency
```

`cost_n` / `profit_n` 在**同品类兼容候选内**做 min-max 翻转归一化；候选只有一个或取值
相同时退化为 1.0（此时分数没有区分度）。`compatibility` 是硬门槛，权重为 0，只做展示位。
交期 `days = deadline - now`，缺失或非法按 30 天兜底；`now` 可注入，便于复现与测试。

### 组合推荐

单品类第一名直接拼接并不总可执行，所以组合在打分之上另做一层：

1. 四种意图各出一套分配：综合最优、货款最低、交期最短、供应商最少。
2. 逐行必须满足起订量；可供量不足时按同一意图顺序**拆给下一家**补足需求量
   （`allow_split=False` 可关闭）。可供量未标注（`stock <= 0`）视为待确认产能，
   不当成 0，并在待询问题里提醒。
3. 全部候选的起订量都高于需求量时（样机、小批量常见），不丢弃该品类：保留第一候选
   作为询价草稿，差额写进 `moqExceptions` 与待询问题。
4. smart 模式下若组合内部冲突（如拆单拼进 AM5 主板），自动换成同品类可配套的候选，
   并把换件原因记在 `adjustments` 里。
5. 与推荐方案完全相同的方案合并进 `alsoSatisfies`；在自己的意图上没有真的更优的方案
   直接丢弃（避免「交期最短但交期没变短」这类噪声方案）。

### 理由

默认模板拼句，数字全部来自打分结果，不依赖大模型：谁被推荐、单价/交期/起订量、
与同样兼容的第二名差在哪、被排除项为什么被排除。传入 `llm(prompt) -> str` 可让模型润色，
**润色文本出现原文没有的数字就丢弃并回退模板**，模型报错或超时同样回退，演示不会因此失败。

## 验收对照

| 验收标准 | 证据 |
|---|---|
| 给定需求 + 候选供给，稳定输出排序 + 打分 + 理由 | `tests/test_scoring_ranking.py`（公式、排序、归一化退化、交期边界、供给顺序打乱结果不变）、`tests/test_reasons_contract.py` |
| 兼容性判断正确（如 CPU/主板匹配） | `tests/test_compatibility.py` 24 项：`M-ATX ≠ ATX`、`DDR4 ≠ DDR5`、`650W ≠ 750W`、`AM5 ≠ LGA1700`、写法差异归一、芯片组推断、CPU 与主板接口交叉冲突 |
| 供应商组合推荐（整机多部件） | `tests/test_combos_quote.py`：五品类推荐组 ¥90,000、拆单补足、集中下单、交期更短方案、预算缺口、组合换件 |
| 输出标准化 JSON | `contract.py` 自检 + `samples/` 五组样例（响应由引擎真实跑出，测试会重跑比对） |
| 与成员1 接口约定一致 | `tests/test_backend_parity.py` 逐字段比对现有 `backend/app/engine.py`（演示数据 + 12 组边界 + 60 组随机需求）；替换后 backend 51 项测试全绿 |
| 金额可人工复算 | `quote.py`：五条各 100 件 = ¥90,000；40 件换 i9 = ¥96,400；单独询 CPU = ¥32,000 / ¥38,400；方案 A/B 差 ¥6,400 |

## 样例

| 文件 | 场景 |
|---|---|
| `request/response-full-pc.json` | 成功：100 台主机，五个品类都有兼容候选，预算缺口列为待询 |
| `request/response-cpu-only.json` | 企业自行组装只询 CPU：候选收窄到一行，¥32,000，`status=ready` |
| `request/response-missing-conditions.json` | 缺预算与交期、数量只有 2 台：照常给候选，起订量与缺失条件列成待询 |
| `request/response-no-candidate.json` | 候选不足：ITX 主板、DDR3 内存、机箱均无可用供给，`status=needs_input` 并说明缺什么 |
| `request/response-smart-messy-specs.json` | smart 模式：写法不统一、可供量不足需拆单、AM5 与 LGA1700 冲突后自动换件 |

## 已知边界

- **DeepSeek 与知乎两路接入未在本次范围内**。README 规划的 `POST /api/v1/sourcing-assistant`
  依赖成员1 的新接口与服务端密钥（`OUTSEA_DEEPSEEK_API_KEY`、`OUTSEA_ZHIHU_ACCESS_SECRET`），
  本引擎只预留了注入点：`match(..., llm=callable)` 用于理由润色，需求解析与资料引用
  待接口定稿后接入。引擎本身不读密钥、不发请求。
- **行业目录字段（`industryIds` / `processIds` / 能力记录）等成员4 的多行业数据交付后再扩**。
  当前跨品类规则写在 `compatibility.CROSS_RULES`、芯片组表写在 `normalize.py`，按行业扩表即可，
  不需要改打分主流程。
- `deliveryAddress`、跨境运费与税费不参与打分，与现有接口规范一致；跨境口径统一前不做换算。
- 库存只用于判断本次能否足量交付与拆单，**不折算成产能**；未标注一律按待确认处理。
- 跨品类的 `score` 不可直接比较（各品类独立归一化）；组合方案之间比较用
  `totalAmount` / `maxLeadTime` / `supplierCount`。
