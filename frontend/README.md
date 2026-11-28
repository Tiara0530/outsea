# frontend/ —— 成员2 · 前端（正式版）

> 职责：需求方端 + 供给方端 + 匹配结果/意向单/私信/收银台展示。
> 技术栈：React 18 + TypeScript + Vite 5（无额外运行时依赖），测试用 Vitest。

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
    ├── api/client.ts     # 统一封装 23 个接口 + ApiError
    ├── types.ts          # 与 docs/03 §2 对齐的类型
    ├── lib/              # 纯函数（金额、状态、会话、格式化）+ 单测
    ├── pages/            # Login / BuyerHome / MatchResult / Connections / Messages / Payment / SupplierHome
    └── mock/data.ts      # 仅登录页演示账号与表单预填
```

## 运行

```bash
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173（需先起后端）
```

> 登录态由后端 httpOnly Cookie 维持；`fetch` 统一带 `credentials: 'include'`。
> 演示账号：`jia`、`a`~`f`，密码 `123456`。

## 测试与校验

```bash
npm test           # Vitest：4 个文件 23 个用例（格式化/价格合计/会话匹配/API 外壳）
npm run typecheck  # tsc --noEmit
npm run build      # 生产构建（产物 dist/，可由 FastAPI 直接托管）
```

## 已实现界面能力

- 登录：真实 `/auth/login`，错误提示，演示账号一键填充；刷新页面自动恢复会话。
- 需求方：发布需求 → 匹配页多选（同品类可多选、整类暂不购入、不兼容不展示）→ 建单 → 意向单 → 支付。
- 意向单：服务端价格快照、状态徽标、支付流水、按供应商私信入口。
- 私信：真实会话列表（未读角标）、3s 增量轮询、发送/已读、买卖双方切换账号互回。
- 供给方：上架供给、查看收到的意向单、私信需求方；上架后需求方「重新匹配」可见。
- 收银台：调用 `/connections/{id}/pay`，支付状态落库，刷新不丢。

## 联调要点

- `docs/03` §1.1：未登录 `40101`，无权限 `40301`；前端按 `code` 判断，不看 HTTP 状态。
- dev 走 Vite 代理，属于同源请求；跨域直连需把地址加进后端 `OUTSEA_CORS_ORIGINS`。
