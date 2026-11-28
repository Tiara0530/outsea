# frontend/ —— 成员2 · 前端

> 职责：需求方端 + 供给方端 + 匹配结果/意向单展示。

## 我的工作（一句话）
用 React + Vite + TypeScript 做两端界面：需求方发需求/看匹配/勾选供应商，供给方上架/管理资源。

## 目录结构（建议）
```
frontend/
├── README.md
├── package.json
├── vite.config.ts
├── index.html
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── api/            # 封装后端接口
    ├── pages/
    │   ├── BuyerHome.tsx    # 需求方：发布需求
    │   ├── MatchResult.tsx  # 匹配结果 + 勾选供应商
    │   ├── SupplierHome.tsx # 供给方：上架资源
    │   └── Connections.tsx  # 意向单
    └── components/
```

## 依赖与被依赖
- 依赖：成员1 接口规范（可先 mock 并行开发）。
- 被依赖：成员5 录 Demo。

## 验收标准
- [ ] 两端页面可操作。
- [ ] 跑通「甲发布需求 → 看到匹配 → 勾选 a,b,e → 生成意向单」全流程。

## 任务清单
- [x] 搭 Vite + React + TS 骨架
- [x] 需求方端（发布需求）
- [x] 匹配结果 + 勾选供应商
- [x] 供给方端（上架/管理）
- [x] 意向单展示
- [x] 封装 api 层，接真实后端（`src/api/client.ts`，经 Vite 代理 `/api` → `127.0.0.1:8000`；仅账号密码与私信仍为前端 mock，消息只存内存）
- [ ] 打磨 UI（配合录 Demo）

> 已实现的界面能力：账号密码登录（演示密码统一 `123456`，点击演示账号自动填充；mock 校验）；需求方发布需求 → 匹配页多选供应商（同品类可选多家）→ 不兼容供给不显示（仅品类标题计数）→ 每品类可选「暂不购入」→ 意向单记录暂不购入品类（仅前端展示，后端契约未含此字段）→ 意向单/供给方主页均可发起私信，切换账号双视角回复。核心链路（发布/上架/匹配/建单）已全部走真实后端；收银台为纯前端演示（支付方式选择、模拟支付、流水号、已支付标记仅存内存）。

## 怎么开始
```bash
cd backend && python main.py          # 先起真实后端（127.0.0.1:8000）
cd frontend
npm install
npm run dev    # http://127.0.0.1:5173
```
核心链路已接真实后端；登录密码统一 `123456`。

> 注解：本机 Git Bash 的 PATH 没有 node/npm，已下载便携版到 `C:\Users\LEGION\Tools\node-v24.22.1-win-x64`。在该终端运行前先 `export PATH="/c/Users/LEGION/Tools/node-v24.22.1-win-x64:$PATH"`；Windows 终端可把该目录加入 PATH。
>
> 已实测的演示路径：发布需求（预填甲）→ 匹配页默认勾选推荐组 → 取消 c、d 只留 a,b,e → 生成意向单；供给方上架更便宜的兼容 CPU（供应商 f）后「重新匹配」，f 会取代 c 成为 CPU 推荐。
