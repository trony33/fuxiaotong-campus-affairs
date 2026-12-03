# 福晓通公网网页版部署与手机 App（PWA）安装指南

本指南帮助团队在 **3—5 分钟内** 将福晓通免费发布到公网 HTTPS 网址，并让 **iPhone（iOS）和 Android 手机** 免应用商店审核直接安装到手机桌面。

---

## 一、第一步：推送最新代码到 GitHub

在仓库根目录执行：

```powershell
cd C:\Users\31101\.gemini\antigravity\scratch\fuxiaotong-campus-affairs
git add .
git commit -m "feat: complete beta fullstack, domain agent, mobile PWA and cloud deploy"
git push origin main
```

---

## 二、第二步：免费云平台 Docker 一键上线（推荐 Render / Zeabur）

### 方式 A：使用 Render（自带免费 HTTPS 网址，推荐）

1. 打开 <https://render.com> 并用 GitHub 账号登录。
2. 点击右上角 **New +** → 选择 **Blueprint**（或 **Web Service**）。
3. 授权并选中仓库 `trony33/fuxiaotong-campus-affairs`：
   - 如果选 Blueprint，Render 会自动读取仓库里的 `render.yaml`，直接点击 **Apply** 即可。
   - 如果选 Web Service，Language 选择 **Docker**，Instance Type 选 **Free**，Health Check Path 填 `/api/v1/health`。
4. 等待约 3 分钟构建完成，你会获得一个类似 `https://fuxiaotong-campus-affairs.onrender.com` 的永久公网 HTTPS 网址！

> **提示：**
> - 免费实例无访问约 15 分钟会自动休眠，首次唤醒需等 20—40 秒；发布会演讲前提前 2 分钟打开一次即可保持热启动。
> - 如需跨重启永久保存用户新建的清单/提醒，可免费注册 [Neon](https://neon.tech) 获取 PostgreSQL 连接串，在 Render 的 **Environment** 中把 `DATABASE_URL` 替换为该连接串（后端已内置 `psycopg` 驱动自动兼容）。
> - 如需启用外部大模型增强模式，在 **Environment** 填入 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL` 即可；留空则使用内置确定性领域引擎，零费用零翻车。

### 方式 B：使用 Zeabur（国内访问速度通常更快）

1. 打开 <https://zeabur.com> 并用 GitHub 登录。
2. 新建 Project → Add Service → Git → 选择 `fuxiaotong-campus-affairs`，自动识别 `Dockerfile` 构建。
3. 在 Networking 中绑定一个免费 `.zeabur.app` 域名（自动配 HTTPS）即可访问。

---

## 三、第三步：手机安装为独立 App（iOS + Android）

公网 HTTPS 网址上线后，打开页面点击右上角 **「📱 手机版」** 即可直接投屏二维码给全班同学扫码，也可以将二维码截图放入 PPT 与 Beta 冲刺博客！

### iPhone / iPad（iOS）如何“下载”使用？
iOS 虽限制第三方安装包（`.ipa`），但 **Apple 官方 Safari 原生支持 PWA（Web App）安装**：
1. 手机扫码后在 **Safari 浏览器** 打开网址（微信内扫码请点右上角 `···` → 选择「在默认浏览器中打开」）。
2. 点击底部工具栏中间的 **分享图标（方框+向上箭头 ⬆）**。
3. 向下滑动点击 **「添加到主屏幕」** → 点右上角「添加」。
4. 返回桌面即可看到 **「福晓通」图标**，点击后全屏独立运行（无 Safari 地址栏，带底部原生导航栏）。

### Android 手机如何安装？
1. 用 **Chrome / Edge / 手机自带浏览器** 打开网址。
2. 点击页面右上角「📱 手机版」→ 点击 **「⬇ 立即安装福晓通应用」**（或点击浏览器右上角 `⋮` →「安装应用」）。
3. 桌面与应用抽屉即出现独立「福晓通」应用图标。
