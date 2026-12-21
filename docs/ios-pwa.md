# Day100 · iPhone 网页与主屏幕

文中的 `<LAN_IP>` 代表当前电脑在可信局域网中的 IPv4 地址，请按实际网络替换。

## 用 iPhone 15 Pro Max 验收

1. 让手机和这台 Windows 电脑使用同一可信 Wi-Fi，保持电脑唤醒、Docker Desktop 和所需服务运行。用相机扫描电脑上的 `.local/phone/iphone.png`，选择 Safari 打开。以脚本生成的当前地址为准。二维码仅包含网页地址。
2. 在「欢迎回来」右侧点「立即注册」，填写昵称、测试邮箱和 8 至 128 位独立密码，点击「注册并登录」。新账号从空白目标列表开始，可创建自己的目标。普通用户使用管理后台当前配置的模型。默认启动不创建演示账号。
3. 在 Safari 的工具栏或「更多」中轻点「分享」，选择「添加到主屏幕」。若选项缺失，向下滚动至「编辑操作」添加它。如有「作为网页 App 打开」，开启后轻点「添加」。从主屏幕打开 Day100，首次可能需要重新登录。操作入口随 iOS 版本变化，见 [Apple 官方步骤](https://support.apple.com/zh-cn/guide/iphone/iphea86e5236/ios)。
4. 「我的」会在检测到独立窗口时显示「已从主屏幕打开」。若仍显示 Safari 标签页，先检查添加时的选项。明文局域网入口是否能作为独立窗口由设备、浏览器和系统版本决定。可继续在线验收，正式版使用下文的可信 HTTPS 域名并重新添加。
5. 在「AI 助手」问“我今天训练到哪里了？接下来先练哪个动作？”。已有 AI 测试账号在验收当天的初始记录是原地踏步 240 秒，下一项是手臂画圈 60 秒。点击表格下一项可查看动作图解和教程。训练进度、打卡或日期变化后，以当时的计划记录为准。

当前演示通过 HTTP 传输。只在可信网络使用专用测试数据，避免输入个人隐私或复用密码。管理端在电脑的 [8103](http://127.0.0.1:8103) 查看对应账号和 AI 调用记录，手机端开放普通账号注册，管理 API 仍仅限员工后台。主项目的 8100 和 8102 使用另一套数据库。

## 真机检查清单

|操作|期望结果|
|---|---|
|在 Safari 和主屏幕分别启动，刷新并退出后再打开|图标清晰。刷新后可续期，退出后需要重新登录。分别确认两个入口的状态|
|竖屏查看「今天」「训练」和「我的」，横屏打开动作详情|标题避开灵动岛，底部五个入口和关闭按钮可触，卡片能纵向滚动，弹窗和背景不抢滚动|
|在助手中使用中文输入法，切换键盘和横竖屏，收起键盘|输入栏、发送键可见。键盘关闭后底部导航恢复，页面无多余空白|
|发起提问，短暂切换 App 后返回，再尝试短暂断网|可续接 Agent 步骤或读取已完成结果，一次提问只创建一个任务。查看下一项、图解和外部链接|
|未来 HTTPS 版本首次联网加载后断网，重启，再恢复网络|离线仅显示连接提示，无法访问个人接口。点击重新连接后重新认证并读取数据|

现有流式协议传送 Agent 执行进度，最终回答和训练表从已完成的任务读取。未实现逐字输出或 iOS 后台常驻。系统彻底结束网页进程后，再次进入助手会查询已提交的任务。尚未发送的文字只在当前窗口保存。

## 启停及故障排查

当前演示没有关闭倒计时。关闭 Docker、电脑休眠或切换无线网络都可能导致访问中断。恢复时在项目根目录的 PowerShell 执行以下命令，按实际 WLAN 地址替换示例 IP。已有数据库和本机模型沿用原配置。

```powershell
.\scripts\local_models.ps1 -Action start
.\scripts\local_models.ps1 -Action status
.\scripts\phone_demo.ps1 -Address <LAN_IP>
```

IP 改变后重新扫新二维码，删除手机旧快捷方式并重新添加。无需打包 Android。首次在其他机器部署需要另行初始化模型与测试账号，详见 [模型配置](../README.md#模型配置)。不使用演示时可手动执行 `.\scripts\phone_demo.ps1 -Action stop` 停止手机实例并保留数据卷。它不关闭主项目和本机模型。

- 先在手机 Safari 打开 健康检查地址 `http://<LAN_IP>:8101/health`。若返回含有 `"code":0` 的 JSON，说明手机已连到演示服务。若一直超时，检查 Wi-Fi 访客隔离、手机本地网络权限、VPN、主机休眠、Docker 和电脑 IP。
- 可在电脑只读检查 `Get-NetConnectionProfile`、`Get-NetFirewallProfile -PolicyStore ActiveStore`、`Get-NetTCPConnection -LocalPort 8101 -State Listen` 和 `Test-NetConnection <LAN_IP> -Port 8101`。本机测试无法证明路由器允许其他设备接入。演示脚本不更改防火墙、网络配置或证书信任。
- 能打开页面但问答失败时先查模型服务状态，再从电脑的「AI 调用记录」查看运行结果。手机无需配置模型地址、API Key 或自行连接模型端口。
- HTTP 局域网访问仅支持联网使用。电脑本机回环地址是开发测试的安全上下文例外，手机访问电脑的私网 IP 不享受该例外。详见 [MDN 的 Service Worker 使用条件](https://developer.mozilla.org/en-US/docs/Web/API/Service_Worker_API/Using_Service_Workers)。

## 发布与缓存

- App 独立构建。Manifest 使用根路径和 `standalone` 模式。提供 192、512、1024 像素 PNG、512 像素 maskable 图标及 180 像素 Apple Touch Icon。更改品牌 SVG 后，在 `frontend` 运行 `node make-icons.mjs` 重新生成，需安装 Playwright Chromium 或通过 `CHROME_CHANNEL=chrome` 使用本机 Chrome。
- `viewport-fit=cover` 配合[四向安全区](https://webkit.org/blog/7929/designing-websites-for-iphone-x/)和 [VisualViewport](https://developer.mozilla.org/en-US/docs/Web/API/VisualViewport) 处理键盘、可见高度与滚动偏移。允许用户缩放。App 与 Android 共用组件，员工后台不注册 App 的 Service Worker。
- 生产构建生成 `/sw.js`。仅在受支持的安全环境注册，Android 内嵌入口跳过。安装阶段只用无凭据请求预缓存构建清单中的 JS、CSS、公开图标和静态离线页，检查响应类型和缓存头。版本来自本次构建内容。入口 HTML、Manifest 和 Worker 需重新验证，带内容哈希的静态资源可长期缓存。
- 导航优先联网，断网回退到不含用户内容的提示页。私有接口、携带授权头的请求、SSE、表单提交和跨域请求均不进入 Worker 缓存。个人数据及访问令牌按当前会话保存在内存，退出时清除。切换目标的选择在刷新后回到当前活动目标，不再把邮箱和目标编号写入浏览器存储。
- 新版本先等待。登录页或「我的」会出现「更新并重新打开」，保存内容后再点。关闭所有旧窗口后新 Worker 也可按浏览器生命周期激活。只清理 Day100 自己旧版本的静态缓存。回到前台时每隔至少一小时检查版本，和演示服务的运行时间无关。

## 正式 HTTPS 方案

1. 使用受控域名，例如 `app.example.org`，在独立生产环境配置 DNS、可信证书和续期。仅对外提供 App HTTPS。将根路径、静态文件、`/api/` 和 SSE 一起反向代理到主项目 App 网关。管理员入口保留独立访问控制，数据库、Redis、模型与本机演示端口均不直接对外。
2. 为生产实例配置独立数据库、密钥与严格的来源白名单。设置 `APP_ORIGINS=https://app.example.org`、`ALLOWED_ORIGINS=https://app.example.org`、`SECURE_COOKIE=true`，员工端使用独立的 `ADMIN_ORIGINS`。更新环境变量后重建相关容器。刷新凭据使用 [HttpOnly、SameSite=Strict 和 Secure](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie) 的同源 Cookie，路径限制为 `/api/v1/auth`。
3. 下面是外层 Nginx 的部署示例，假设 TLS 终止和 App 网关位于同一宿主机。替换域名和证书路径。若有多层代理，逐层确认 SSE 禁止缓冲，CDN 绕过所有 API 并保留 `no-store`。参见 [Nginx 代理缓冲说明](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_buffering)。

```nginx
server {
    listen 443 ssl;
    server_name app.example.org;
    ssl_certificate     /etc/tls/app/fullchain.pem;
    ssl_certificate_key /etc/tls/app/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8102;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header Connection "";
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 1h;
        gzip off;
    }
}
```

4. 实际上线前检查证书链、HTTPS 跳转、`/manifest.webmanifest` 和 `/sw.js` 的 MIME、Worker 根作用域及更新提示。在新域名重新登录，执行真机清单并检查缓存条目。通过正式域名生成新的网页二维码。此方案没有在当前电脑开放公网、配置 DNS 或修改信任设置。

## 复测命令

以下命令需要在独立测试环境中准备两套验收账号和合成记录。普通启动和注册不会创建这些文件。真实问答会新增一条提问和运行记录。断言依赖验收当天的合成首组记录。如训练状态已改变，先按新记录核对预期。Playwright 只模拟设备视口和输入事件。

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Resolve-Path .local).Path 'pw-browsers'
$env:FIT_QA_USER, $env:FIT_QA_PASS = Get-Content .local/phone/ai/login.txt
$env:QA_USER, $env:QA_PASS = Get-Content .local/ai/login.txt
$env:CHROME_CHANNEL = $null
$env:PHONE_DEMO = '1'
$env:IOS_QA = '1'
$env:IOS_LIVE = '1'
$env:E2E_URL = 'http://<LAN_IP>:8101'
Set-Location frontend
pnpm build
pnpm exec playwright install webkit
pnpm exec playwright test e2e/ios.spec.ts --workers=1
# 可选，以下两行会新增一个合成的普通验收账号
$env:SIGNUP_QA = '1'
pnpm exec playwright test e2e/signup.spec.ts --workers=1
$env:E2E_URL = 'http://127.0.0.1:8102'
$env:PWA_QA = '1'
$env:PWA_ENGINE = 'webkit'
pnpm exec playwright test e2e/pwa.spec.ts --workers=1
$env:PWA_ENGINE = 'chrome'
$env:CHROME_CHANNEL = 'chrome'
pnpm exec playwright test e2e/pwa.spec.ts --workers=1
```
