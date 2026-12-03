# deploy/ —— 成员5 · 测试/部署/交付（正式版）

> 职责：端到端验证、容器化部署、Demo 录制、提交材料。
> 接口与契约见 `docs/03-接口规范.md`；本地开发见 `backend/README.md`、`frontend/README.md`。

## 目录

```
deploy/
├── Dockerfile          # 多阶段：Node 构建前端 -> Python 运行时（API + SPA 单容器）
├── docker-compose.yml  # 一键起服务，数据落在 outsea-data 卷
├── .env.example        # 环境变量样例（JWT 密钥、数据库 URL、CORS）
└── README.md
```

## 一、本地开发（推荐联调方式）

```bash
# 1) 后端（默认 0.0.0.0:8000，自带演示数据）
cd backend
python -m venv .venv && . .venv/Scripts/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py --reset        # 清空并重建演示数据
python main.py                # 启动 API

# 2) 前端（Vite dev server，/api 代理到 8000）
cd frontend
npm install
npm run dev                   # http://127.0.0.1:5173
```

演示账号：`jia`（需求方）、`a`~`f`（供给方），密码统一 `123456`。

## 二、容器一键部署

### 给所有访客开启 AI 找厂

在 Windows 本机验证时，从仓库根目录运行 `python deploy/start-local.py --check-ai`。
启动器会准备后端依赖、构建前端并在浏览器打开本机页面，随后用德国贴牌主机的
100 台与 20 台需求分别调用一次模型。服务仅监听本机。

安装后端依赖后，从仓库根目录运行 `python backend/app/sealed_key.py`。
在终端的隐藏输入提示中粘贴 DeepSeek API Key。工具生成可随代码提交的
`backend/deepseek.key.enc`，并把解锁文件存到运行者的用户目录
`~/.outsea/deepseek.unlock`。本机以同一用户重启后端即可读取。
把解锁文件保存在仓库外；迁移服务器或更换电脑时需要用到它。

部署时让镜像包含上述密文，在部署平台的后端 Secrets 中添加
`OUTSEA_DEEPSEEK_UNLOCK_KEY`，值为解锁文件的完整内容，随后重新部署。
已有 `OUTSEA_DEEPSEEK_API_KEY` 的服务会优先使用直接配置的 API Key。
打开部署网址的 `/demo/selection.html`，点击「用 AI 分析候选厂商」即可免登录试用。
成功时会显示 DeepSeek 已调整候选顺序。访客接口只使用公开目录，每个服务进程每分钟最多发起 12 次访客模型调用。

```bash
# 仓库根目录执行
docker compose -f deploy/docker-compose.yml up -d --build
# 访问 http://localhost:8000 （同一端口提供 SPA 与 /api/v1/*）
curl http://localhost:8000/api/v1/health
```

- 数据卷 `outsea-data` 持久化 SQLite；执行 `python main.py --reset` 等价操作可在容器内运行：
  `docker compose -f deploy/docker-compose.yml exec api python main.py --reset`
- 生产必须覆盖 `OUTSEA_JWT_SECRET`；需要 Postgres 时改 `OUTSEA_DATABASE_URL`（镜像已装 `psycopg`）。

## 三、验收清单（提交前逐项打勾）

- [ ] `cd backend && python -m pytest` 全绿（44 项）
- [ ] `cd frontend && npm test` 全绿（23 项）、`npm run typecheck`、`npm run build` 通过
- [ ] `python backend/main.py --demo` 输出推荐组 `['S001','S002','S003','S004','S005']`
- [ ] 起服务后 `python backend/scripts/smoke.py http://127.0.0.1:8000` 打印 `SMOKE OK`
- [ ] 重启后端后数据仍在（登录 → 意向单/消息可复现）
- [ ] Demo 视频展示：登录 → 发布需求 → 匹配 → 勾选建单 → 私信 → 支付
- [ ] `docs/03` 与实际路由/字段/错误码一致
