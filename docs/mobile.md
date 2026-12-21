# 手机 App 与独立演示

文中的 `<LAN_IP>` 代表当前电脑在可信局域网中的 IPv4 地址，请按实际网络替换。

## 在手机上体验

手机与电脑需连接同一可信 Wi-Fi。登录页点「立即注册」就能创建普通用户，注册后自动登录。手机网页与连接同一网关的 Android 共用账号。新用户从空白目标列表开始。默认启动不会写入演示账号或任务。局域网 HTTP 连接未加密，请使用测试邮箱和单独的密码，避免输入真实隐私。二维码只包含访问地址。

|方式|入口|
|---|---|
|[iPhone Safari 与主屏幕](ios-pwa.md)|扫描 `.local/phone/iphone.png`，打开后点「立即注册」。|
|Android 8 及以上|将 `.local/Day100-android.apk` 传到手机。需支持较新 WebView 和 ES 模块|
|通用浏览器预览|扫描 `.local/phone/scan.png`，支持注册或登录|
|可选 Mock 演示|仅在指定 `-SeedDemo` 后使用 `.local/phone/login.txt` 第一行的邮箱和第二行的密码|
|电脑查看演示数据|登录 [演示管理后台](http://127.0.0.1:8103)。凭据分别为 `.local/phone/console.txt` 和 `.local/phone/operator.txt`|

在 8103 的「内容管理」发布内容后，用手机打开「训练 → 动作库」或「训练 → 教程」验收。8100 的变更只对应 8102。Android 推荐使用 1.2.1 及以上版本，后续编辑及上下架不必重新安装。内置图解在包内，新上传图片通过当前 App 网关读取。详见[内容指南](content.md)。

App 的「今天」提供目标切换、周历和行动。「计划」可进入路线图、每日行动、复盘和调整。「AI 助手」可问“我今天训练到哪里了？”或“上次训练做了什么？”。体验计划初建时会记录三组示例动作，跨天后按计划日历展示，休息日不会虚构当天训练。「训练」支持动作图解、教程、逐组记录和历史。「我的」包含个人设置和退出。

## 启动演示和手动停止

在项目根目录的 PowerShell 下运行。需要 Docker Desktop、Compose 和 uv。若要打包还需 Windows、JDK 17、Node 24、pnpm 11 以及已安装的前端依赖。首次打包会联网获取构建工具并核对 SHA-256。

```powershell
.\scripts\phone_demo.ps1
```

网卡较多时加 `-Address` 并传入当前电脑 Wi-Fi 的私有 IPv4 地址。脚本保留已有账号。需要 Mock 测试数据时可显式加 `-SeedDemo`，该选项创建演示账号并填入示例计划。iPhone 直接使用网页，电脑地址改变后请重新扫码并更新主屏幕入口。仅在需要重新构建 Android 安装包时添加 `-BuildApk`，旧包内地址不会自动变化。

```powershell
.\scripts\phone_demo.ps1 -Action stop
```

- 独立 Compose 项目 day100-phone 使用独立 PostgreSQL、Redis、网络、JWT 密钥和账号，与主项目的 8100、8102 分离。演示网关只在所选私网 IP 的 8101 端口提供 App、个人接口和指定安装包，开放普通用户注册。员工入口仅绑定本机回环地址的 8103 端口。
- 8101 和 8103 没有自动关闭倒计时。保持电脑、Docker 和所需模型进程运行。手动执行上面的 stop 命令会停止手机实例并保留数据卷。出现连接问题时检查电脑休眠、Docker 状态、Wi-Fi 访客隔离、VPN 和防火墙。
- 测试包含 Chrome 的 390×844 触控模拟和 Windows WebKit 的 iPhone 视口模拟。实体设备安装、系统 WebView 兼容性和路由器隔离需要在真实手机上确认。

## 构建方式

`android/src/MainActivity.java` 和 `frontend/dist/app` 组成混合应用。脚本、样式和初始动作图解从包内加载，登录、计划、训练和助手仍需连接服务。HTTPS 版本使用包内入口。局域网 HTTP 演示从同源网关获取精简的 /android-launch 启动页以建立局域网来源，再由 WebView 加载包内资源。仅请求 INTERNET 权限，限制 WebView 文件访问、外部导航和明文地址，外部教程由系统浏览器打开。APK 不包含后台静态资源、账号密码或模型密钥。

```powershell
python scripts/build_android.py --server https://app.example.org
```

将示例地址换成部署好的 App 网关域名，并同步配置 APP_ORIGINS 和 SECURE_COOKIE。只对独立局域网演示使用 `--demo --server http://私网地址:8101`。工具链使用固定版本的 Android API 35、AAPT2、D8 和 apksig，检查包内资源、压缩完整性、对齐与 v2/v3 签名。开发签名和构建缓存只位于 `.local/android`，请勿发布该目录。商店发布应另行配置正式签名、版本号和 HTTPS 域名。

## 自动化验证

下例依赖演示数据，请在显式使用 `-SeedDemo` 启动的独立测试环境中运行。根据实际网卡替换地址。

```powershell
$env:CHROME_CHANNEL = 'chrome'
$env:PHONE_DEMO = '1'
$env:E2E_URL = 'http://<LAN_IP>:8101'
$env:ADMIN_URL = 'http://127.0.0.1:8103'
$env:DEMO_PASSWORD = (Get-Content .local/phone/login.txt)[1]
$env:ADMIN_PASSWORD = (Get-Content .local/phone/console.txt)[1]
$env:OPERATOR_PASSWORD = (Get-Content .local/phone/operator.txt)[1]
Set-Location frontend
pnpm exec playwright test e2e/phone.spec.ts e2e/admin.spec.ts
```
