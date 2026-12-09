# 云盘共享（CloudShare）· fnOS 原生应用

把 **夸克网盘 / 百度网盘 / 123 云盘 / WebDAV** 变成家人朋友都能用的私人网盘。

管理员在 NAS 上接入自己的会员账号；家人和朋友只需要一个本站账号，提交分享链接后，由 NAS 统一转存、下载到本地，再从网页取回文件。整个过程不会暴露管理员网盘密码，也不会让多个家庭、多个地点直接访问同一个网盘账号。

> 本项目是 fnOS 的第三方 FPK 应用，通过网盘网页端接口工作，并非网盘官方客户端。请仅用于自己合法拥有的内容与账号，遵守各网盘服务条款。

---

## 功能

### 用户

- 注册 / 邀请码注册（管理员可关闭注册）
- 提交夸克、百度、123 云盘分享链接，支持提取码
- 百度网盘可直接复用飞牛官方「百度网盘」应用的登录态
- WebDAV 文件 / 目录浏览与提交
- 任务在后台自动转存、下载到 NAS，网页实时查看进度
- 文件列表、单文件下载（支持 Range / 断点续传）
- 整个任务打包为 ZIP 下载
- 显示下载配额、限速、并发数、缓存到期时间
- 修改密码、深浅色主题、手机端底部导航

### 管理员

- 夸克扫码登录、百度扫码登录
- 百度网盘（飞牛联动）：复用官方百度网盘应用登录，无需 Cookie / 扫码
- 123 云盘：账号密码登录，用户分享链接直下
- 粘贴浏览器 Cookie 登录（备用方式）
- WebDAV 地址 + 账号密码 / 根目录
- 多网盘账号、测试连接、启用 / 停用
- 用户管理：新建、编辑、禁用、重置密码
- 按用户限制：
  - 可用网盘类型
  - 下载配额（每天 / 每月 / 长期）
  - 下载限速（KB/s）
  - 同时进行的任务数
  - 本地缓存保留天数
- 邀请码：次数、有效期、预设配额 / 限速 / 权限
- 全站设置：站点名、公告、注册模式、默认限额、全局限速、单任务体积、缓存总量、并发数、存储目录
- 任务管理：查看所有用户任务、失败重试、删除
- 操作日志

### 下载模型

```text
用户提交分享链接
      │
      ├─ 夸克 / 百度（Cookie）：转存到云端临时目录 → NAS 下载一次 → 清理
      ├─ 百度（飞牛联动）：用官方应用登录态调用分享下载接口 → NAS 下载
      └─ 123 云盘：用 123 账号获取分享直链 → NAS 直接下载
      │
      ▼
NAS 下载到本地 storage/tasks/<task>（断点续传、进度、失败重试）
      │
      ▼
用户在网页下载（按用户限速 / 已计入配额）
```

因此网盘侧只会看到 **NAS 一个出口 IP、一次下载**，而不是每位家人各自登录、各自下载。

---

## 自动更新

应用接入本机「应用更新管理器」（`fnos-update-manager`）：

- 后台定期检查 `app_key=cloudshare` 的更新
- 自动下载并做 SHA-256 校验
- 通过更新管理器原地升级，不要求用户手动下载 FPK 或手动卸载
- 升级完成后自动重启 CloudShare

设置 → 运行 → 可以开关「自动更新」，并查看当前是否最新版本。版本发布源同时支持 NAS 文件线路、备用域名和 GitHub Release；更新界面不展示原始域名。

## 安装

### 方式一：应用中心手动安装

1. 在 fnOS 应用中心 → 手动安装，选择 `cloudshare-1.2.2.fpk`。
2. 安装向导里设置管理员用户名、密码（建议至少 8 位）和站点名称。
3. 安装完成后从桌面图标打开「云盘共享」。

### 方式二：命令行

```bash
sudo appcenter-cli install-fpk cloudshare-1.2.2.fpk
sudo appcenter-cli start cloudshare
```

如果安装时没有填写管理员密码，应用首次启动会在日志里生成一次性安装口令：

```bash
sudo grep '安装口令' /vol1/@appdata/cloudshare/logs/service.log
# 或
sudo cat /vol1/@appconf/cloudshare/setup_token
```

打开网页后输入口令即可创建管理员。

### 访问地址

应用监听 `19021` 端口：

```text
http://<NAS-IP>:19021
```

桌面入口以独立标签页打开，避免 iframe 第三方 Cookie 导致登录态失效。若要通过公网访问，建议使用 fnOS 自带的反代 / 网关并启用 HTTPS。

---

## 首次配置

1. 登录管理员账号。
2. 打开「网盘账号」→「添加账号」：
   - **夸克**：推荐「扫码登录」，用夸克 App 扫码；也可以粘贴浏览器 Cookie。
   - **百度**：推荐「扫码登录」，用百度网盘 App 扫码；也可以粘贴包含 `BDUSS`、`STOKEN`、`BAIDUID` 的 Cookie。
   - **WebDAV**：填写地址（如 `https://dav.example.com/dav`）、用户名、密码，根目录可选。
3. 点击「测试」确认连接正常。
4. 打开「邀请码」生成一个邀请码，发给家人朋友；或直接在「用户」里为他们创建账号。
5. 在「设置」里配置默认配额、限速、缓存目录等。

### 如何获取 Cookie（备用方式）

**夸克**

1. 浏览器登录 `https://pan.quark.cn`。
2. 打开开发者工具 → Network → 任意一个 `drive.quark.cn` 请求。
3. 复制请求头里的 `Cookie`，至少包含 `__puus` / `__pus`。

**百度**

1. 浏览器登录 `https://pan.baidu.com`。
2. 开发者工具 → Network → 任意请求 → 复制 `Cookie`。
3. 至少需要 `BDUSS`、`STOKEN`、`BAIDUID`。

Cookie 会使用本机密钥加密后保存在 SQLite 中，接口不会回传明文。

---

## 用户使用

1. 用邀请码注册，或使用管理员创建的账号登录。
2. 首页「快速提交」粘贴夸克 / 百度分享链接；也可以点「提交链接」选择 WebDAV 文件。
3. 在「我的文件」查看进度；完成后可以：
   - 点击文件逐个下载
   - 点击「打包下载」获取整个任务的 ZIP
4. 缓存到期后由后台自动清理；下载配额按任务完成时的实际大小计入。

---

## 数据与目录

以默认安装卷为例：

| 路径 | 内容 |
| --- | --- |
| `/vol1/@appdata/cloudshare/cloudshare.db` | SQLite：用户、任务、账号、日志 |
| `/vol1/@appdata/cloudshare/storage/tasks/` | 下载缓存（可在设置里改存储目录） |
| `/vol1/@appdata/cloudshare/secret.key` | 凭据加密主密钥（0600） |
| `/vol1/@appdata/cloudshare/logs/service.log` | 服务日志 |
| `/vol1/@appconf/cloudshare/setup_token` | 首次安装口令（初始化后自动删除） |

升级前 `cmd/upgrade_init` 会自动备份数据库到 `backups/`。卸载默认保留数据目录，重装后可继续使用。

---

## 安全设计

- 密码：`scrypt` 加盐哈希（N=16384, r=8, p=1）
- 会话：随机 256-bit token，服务端只保存 SHA-256 哈希；HttpOnly + SameSite=Lax Cookie
- CSRF：所有写请求要求 `X-Requested-With: CloudShare`，并配合 SameSite
- 网盘 Cookie：本机密钥派生的 SHA-256-CTR + HMAC-SHA256 认证加密后落库
- 路径：所有文件名 / 相对路径标准化，拒绝 `..`；下载与 ZIP 均校验最终路径位于任务目录内
- 权限：应用以独立低权限用户运行；所有云盘任务使用管理员配置的账号，普通用户不接触凭据
- 登录限速：同一 IP + 用户名连续失败会临时锁定
- 管理端接口统一校验 `role=admin`
- 所有下载都经过应用配额 / 限速检查，不直接暴露 NAS 文件路径

---

## 已知限制

- 夸克 / 百度接口来自网页端，属于非官方接口，可能随服务端调整而变化；失效时需要更新应用。
- 扫码登录需要对应 App；Cookie 登录在账号退出、改密、风控时需要重新获取。
- 网盘分享可能禁止转存、需要提取码、或触发验证码；此类任务会明确失败并提示。
- 转存会临时占用网盘空间，任务完成后自动删除临时目录；若进程在下载中途异常退出，可能残留临时目录，需要手动删除。
- 百度非会员账号的 PCS 下载速度受账号限速影响。
- “下载配额”在任务下载到 NAS 完成时计入，删除任务不会退回配额。
- 单任务会下载分享中的全部内容；暂不支持只选择其中部分文件。
- 公网访问请自行配置 HTTPS / 反代 / 访问控制；不要把 19021 直接裸露在公网。

---

## 开发与构建

目录结构：

```text
cloudshare/
├── app/
│   ├── server/          # Python 3 标准库后端
│   │   ├── main.py
│   │   ├── httpapi.py
│   │   ├── worker.py
│   │   ├── providers/   # quark / baidu / webdav
│   │   └── ...
│   └── ui/              # 无构建步骤的 SPA
├── cmd/                 # 生命周期脚本
├── config/              # privilege / resource
├── wizard/install
├── manifest
└── ICON*.PNG
```

本地运行：

```bash
cd app/server
python3 main.py --data /tmp/cs-data --etc /tmp/cs-etc --web ../ui --port 19021
```

构建：

```bash
fnpack build -d .
```

打包产物为 `cloudshare.fpk`。纯 Python 标准库实现，`platform=all`，不依赖第三方 Python 包。

测试建议：

```bash
# 本地 WebDAV 冒烟测试可用任意 WebDAV 服务
curl -u user:pass -X PROPFIND -H 'Depth: 1' http://127.0.0.1:19030/dav/
```

---

## 故障排查

| 现象 | 处理 |
| --- | --- |
| 打不开网页 | `sudo appcenter-cli list` 看状态；`sudo tail -f /vol1/@appdata/cloudshare/logs/service.log` |
| 启动失败、端口占用 | 确认 19021 未被占用；`sudo /var/apps/cloudshare/cmd/main stop` 后重试 |
| 扫码后一直等待 | 检查 NAS 是否能访问 `passport.baidu.com` / `uop.quark.cn`；百度二维码有有效期 |
| 任务一直“转存中” | 网盘账号可能被风控、空间不足、分享禁止转存；看任务错误与日志 |
| 下载 401/403 | 重新扫码或更新 Cookie |
| 忘记管理员密码 | 停止应用，删除 `cloudshare.db` 中对应账号不推荐；可备份数据库后重新初始化（会丢失用户） |
| 升级后数据在吗 | 数据库和 storage 在 `/vol1/@appdata/cloudshare`，升级脚本会先备份 |

---

## 许可与声明

本项目代码用于个人 NAS 场景的学习与自用。夸克、百度、WebDAV 等名称与接口归各自权利人所有。请勿将本应用用于传播侵权内容、账号出租、商业代下载或其他违反服务条款的用途。
