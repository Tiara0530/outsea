# frontend/ —— 成员2 · 前端（正式版）

> 职责：需求方端 + 供给方端 + 匹配结果/意向单/私信/收银台展示。
> 技术栈：React 18 + TypeScript + Vite 5（无额外运行时依赖），测试用 Vitest。

## 交互演示

双击 [public/demo/index.html](public/demo/index.html) 即可离线试用工作台。运行项目后，也可在登录页点「免登录体验 OUTSEA 决策工作台」。演示支持市场周期切换、查看报价历史、拆单试算、记录知乎选型理由和下载摘要。图表使用固定样本，现价取自项目种子数据。知乎原文与搜索需要联网，演示中的选型理由保存在当前浏览器。

## 目录结构

```
frontend/
├── index.html
├── vite.config.ts        # dev server 5173，/api 代理到 127.0.0.1:8000
├── vitest.config.ts
├── package.json          # dev/build/test/typecheck 脚本
└── src/
    ├── main.tsx
    ├── App.tsx           # 会话恢复、视图状态机、数据装载
    ├── api/client.ts     # 统一封装业务接口 + ApiError
    ├── types.ts          # 与 docs/03 §2 对齐的类型
    ├── lib/              # 纯函数（金额、状态、会话、格式化）+ 单测
    ├── pages/            # Login / BuyerHome / MatchResult / Connections / Messages / Payment / SupplierHome
    └── mock/data.ts      # 仅登录页演示账号与表单预填
```

## 运行

```bash
cd frontend
npm ci
npm run dev        # http://127.0.0.1:5173（需先起后端）
```

> 登录态由后端 httpOnly Cookie 维持；`fetch` 统一带 `credentials: 'include'`。
> 演示账号：`jia`、`a`~`f`，密码 `123456`。

## 测试与校验

```bash
npm test           # Vitest：采购选择、消息合并、价格快照、格式化及接口契约
npm run typecheck  # tsc --noEmit
npm run build      # 生产构建（产物 dist/，可由 FastAPI 直接托管）
```

## 已实现界面能力

- 登录：真实 `/auth/login`，错误提示，演示账号一键填充；刷新页面自动恢复会话。
- 需求方可在同一设备恢复未发布的需求草稿，每个账号的新需求和已发布需求分别保存。匹配页支持按品类拆分数量、比较前后两次匹配、查看单条报价的历史价格并一键采用更便宜的报价。意向单按各行分配量计价，允许超预算建单。
- 意向单：服务端价格快照、状态徽标、支付流水、按供应商私信入口。
- 私信：真实会话列表（未读角标）、3s 增量轮询、发送/已读、买卖双方切换账号互回。
- 供给方：管理本人供给（上架、编辑、下架），从历史订单的价格快照联系需求方。
- 收银台：调用 `/connections/{id}/pay`，支付状态落库，刷新不丢。

## 录制演示

1. 普通窗口登录买家 `jia`，无痕窗口登录供应商 `a`。在独立演示库中发布 100 台主机、预算 50,000 元的需求。
2. 在匹配页跳过 CPU 和电源。使用演示种子报价时，主板、显卡和内存共 52,000 元，页面提示超出预算 2,000 元。
3. 供应商上架一颗兼容 CPU。买家点击「重新匹配」，可以看到新增供给和保留的跳过项；点击「采用最新推荐」会切回服务端的推荐组合。
4. 以主板、显卡和内存三项生成意向单。双方从同一单互发私信，再由买家模拟付款。刷新并打开意向单，可核对原金额和流水号。

## 联调要点

- `docs/03` §1.1：未登录 `40101`，无权限 `40301`；前端按 `code` 判断，不看 HTTP 状态。
- dev 走 Vite 代理，属于同源请求；跨域直连需把地址加进后端 `OUTSEA_CORS_ORIGINS`。

### 知乎选型参考

匹配页的备选报价和省预算方案可展开型号与交期对照。点击展开会按规格检索，填写用途可再次检索。页面区分实时知乎摘要、预选原文和相近型号。报价与订单金额继续由采购接口提供。

本地启动后端时设置环境变量 `OUTSEA_ZHIHU_ACCESS_SECRET`（也可写在 `backend/.env`），Docker Compose 启动时可在 `deploy/.env` 配置同名变量，重启服务后生效。买家通过 `GET /api/v1/references/zhihu?q=...` 读取结果。未配置时仍可看预选资料或在知乎继续搜索。
