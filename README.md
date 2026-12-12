# 微信公众号每日推文插件 v0.4.6

每天自动：按公众号主题选题 → DeepSeek 生成推文 → 微信排版 + 生成封面 → 推送草稿箱（或自动发布）。

## 先说清一个关键点

公众号后台通过第三方接入 DeepSeek，通常是**自动回复/客服**用的，它**不会**给这个插件提供写稿和发文权限。
这个插件走的是微信官方服务端 API，需要另外准备两样东西：

1. **DeepSeek API Key**（写稿用）：在 DeepSeek 开放平台创建，和公众号里接的那个不是一回事。
2. **公众号开发者密钥 AppID / AppSecret**（发文用）：微信开发者平台 `developers.weixin.qq.com/platform` 用管理员微信扫码 → 我的业务 → 公众号 → 基础信息 → 开发密钥。AppSecret 只显示一次，立刻存好；重置会让旧的立即失效，如果第三方 DeepSeek 服务也在用同一个密钥，先别乱重置。

密钥**不要发到聊天里，也不要写进 config.json**，只放运行机器的环境变量：

```
DEEPSEEK_API_KEY=...
WECHAT_APPID=wx...
WECHAT_APPSECRET=...
```

## 账号类型决定能不能全自动发布

- **企业主体已认证**（含个体工商户认证）/ 认证服务号：可以草稿 + API 自动发布，全自动。
- **个人主体订阅号**：个人主体不支持微信认证，API 直接发布会被拒（错误 48001）。这种号插件会自动生成并推到**草稿箱**，你每天到后台点一下「发表」即可，其余全自动。

不确定自己是哪种：公众号后台 → 账号详情 → 主体信息 / 认证情况。

## IP 白名单（最容易卡的一步）

微信要求调用 API 的机器公网 IP 在白名单里，否则报 40164。
开发者平台 → 公众号详情 → API IP 白名单 → 把**运行插件那台机器**的公网 IP 加进去。
所以建议把插件放在固定 IP 的机器上跑（例如你的腾讯云服务器），家里宽带 IP 会变，每次变都要重新加。

## 使用

1. 装依赖：`pip install -r requirements.txt`（只有封面生成需要 Pillow）
2. 设置上面三个环境变量。
3. 打开面板：Windows 双击 `start_panel.bat`，或 `python main.py`
4. 填公众号名称、主题定位、目标读者、选题池、发布时间，发布模式先选「推送到草稿箱（推荐）」，保存配置。
5. 点「测试微信连接」确认密钥和白名单没问题（点了会弹窗报结果：成功/失败原因；密钥没填会弹窗提醒先去设置里填），再点「生成今日推文」看效果，最后「推送到草稿箱」到后台检查排版。
6. 个人订阅号未认证就一直用草稿模式（插件会拦住自动发布，避免白报错）；以后换成企业/个体户已认证号，再把账号类型和模式一起切换。

## 每天自动跑

- **Windows**：任务计划程序新建每日任务，时间设为你想要的发布时间，操作选运行 `run_daily.bat`（电脑要开机）。
- **Linux / 腾讯云服务器**：`python main.py --daemon` 常驻（建议用 systemd 托管），或 crontab 每天跑 `python main.py --once`。
- 同一天重复运行会自动跳过，防止重复推文；手动强跑加 `--force`。

## 界面布局（v0.4.6）

- 主区三个标签页：**推文编辑**（生成/推送/预览）、**公众号定位**（名称/主题/读者/语气）、**选题池**（一行一个）。
- 右上角 **⚙ 设置**：**密钥设置**（DeepSeek Key、微信开发者 AppID/AppSecret，保存在本机 `keys.local.json`，切勿外发）、**每日发布**（发布时间、发布模式、账号类型、模型、密钥后缀）、**外观与语言**（界面主题浅色/深色/蓝色/绿色、字体大小、简体中文/English），保存后立即生效。
- 外观偏好存在 `app_settings.json`。

## 多账号切换

- 面板顶部下拉随时切换账号；「新建账号」加新号，每个账号独立保存主题定位、选题池、发布时间、发布模式和历史记录，改主题互不影响。切换前会自动保存当前账号的修改。
- 全部账号配置在 `accounts.json`（不含密钥）。
- 多个账号的微信密钥用后缀区分：在账号配置里填「密钥后缀」`2`，环境变量就用 `WECHAT_APPID_2` / `WECHAT_APPSECRET_2`；第一个账号不填后缀，用 `WECHAT_APPID` / `WECHAT_APPSECRET`。DeepSeek Key 多个账号可共用一个。
- 命令行：`python main.py --list-accounts` 看全部账号；`--once --account 账号名` 跑指定账号；`--once --all` 跑全部；`--daemon` 常驻时每个账号到自己的时间自动跑，面板里改了主题/时间不用重启。

## 自动更新

原理：软件启动时去一个固定网址拉 `version.json`，和自己的版本号比，有新版就弹窗问用户，确认后下载 **Setup 安装包**、校验文件大小和 SHA256（不对会自动重下一次），然后软件退出、安装包**静默安装**覆盖旧版、自动重启新版。安装目录是 `%LOCALAPPDATA%\Programs\WeChatPublisher`（当前用户目录，不需要管理员权限）；账号配置、密钥和历史记录都在 `%APPDATA%\WeChatPublisher`，更新和卸载都不会动它们，不会丢。

> 旧版用 zip 解压覆盖运行中的 exe 更新，会报 `Failed to load Python DLL`，已停用；现在只走安装包静默更新，程序也是 onedir 结构（exe + `_internal` 文件夹），不要只拷单个 exe 出来用。

配置步骤：
推荐放 GitHub，项目已配好自动发版：

1. 在 GitHub 新建仓库，把本项目推上去（`keys.local.json` 等密钥文件已被 .gitignore 排除，不会上传）。
2. 发新版：改 `engine/publisher.py` 里的 `APP_VERSION` 后 push 到 main，或打标签 `git tag v0.4.6 && git push origin v0.4.6`。GitHub 会自动在 Windows 上跑测试、编译 onedir、用 NSIS 打 Setup 安装包和 zip、生成带校验码的 `version.json` 并发布 Release（见 `.github/workflows/release.yml`；该版本 Release 已存在会自动跳过，不重复发）。
3. 软件里填的更新地址固定用：`https://github.com/ahaha132/wechat-publisher/releases/latest/download/version.json`，永远指向最新版，不用改。填在 设置 → 外观与语言 → 软件更新，保存后每次启动自动检查，也可以点主界面的「检查更新」。

不用 GitHub 时也可以手动：`python publish_update.py 安装包.exe 版本号 安装包下载地址 "更新说明" [zip路径 zip下载地址]` 生成 version.json，和安装包（及 zip）一起传到 Gitee/腾讯云服务器。

## 安全默认

- 默认只进草稿箱，不直接发布；自动发布前有二次确认。
- 生成提示词要求不编造新闻、价格、日期和数据；但 AI 写的内容仍建议抽查，尤其参数类内容。
- 没配 DeepSeek Key 时用本地模板兜底，并在日志/正文里明确标注。
- 历史记录在 `history.json`，选题按天轮换并避开最近 14 天用过的。
