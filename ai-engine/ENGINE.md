# 配件匹配引擎

新版代码位于 `backend/app/matching_engine/`。它按品类核对规格、评分并给出原因，也能输出货款、交期、拆单和供应商组合。默认采用严格规格匹配。工厂的生产能力、排产和样机费用使用厂商目录与询价答复。

## 本地检查

在仓库的 `backend` 目录安装 `requirements.txt`，再执行：

```sh
python -m pytest
python main.py --demo
```

`GET /api/v1/match/{demandId}` 继续返回原来的配件匹配结果。加上 `?report=true` 可查看新版引擎输出。两个入口都限该需求的创建者访问。新版报告包括 `plans`（组合与报价）、`unmet`（未满足品类）、`openQuestions`（待询）和 `explanations`（理由）。组合报价仅含配件货款。

仓库现有的演示基准为 100 台主机，五类配件的货款是 ¥90,000。独立组件支持结构化规格、组合兼容性检查和结果校验。测试读取已有的种子数据，核对合计与接口输出。生产询价服务的入口、目录与配置见[双 API 与目录接入](README.md)。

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
