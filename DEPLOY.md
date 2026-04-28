# 赛博墓地后端 - Railway 部署

## 方式一：GitHub 一键部署（推荐）

1. 把 backend 目录推送到 GitHub：
```bash
cd backend
git init
git add .
git commit -m "backend"
# 在 GitHub 创建仓库 cyber-cemetery-backend
git remote add origin https://github.com/你的用户名/cyber-cemetery-backend.git
git push -u origin main
```

2. 打开 https://railway.app → New Project → Deploy from GitHub
3. 选择 cyber-cemetery-backend 仓库
4. Railway 自动检测 Python 项目并部署
5. 得到一个 URL：`https://xxx.railway.app`

## 方式二：Render（备用）

打开 https://render.com → New Web Service → 连接 GitHub 仓库，同样自动部署。

## 部署后更新前端 API 地址

后端部署成功后，更新前端配置：
编辑 `web/src/lib/api.ts`，把第一行改为：
```ts
const API_BASE = "https://你的后端.railway.app";
```

然后重新部署前端：
```bash
cd web
npx vercel --prod --yes --token 你的token
```
