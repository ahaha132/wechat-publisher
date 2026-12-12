@echo off
setlocal EnableDelayedExpansion
chcp 936 >nul
cd /d %~dp0
title WeChatPublisher 一键配置
echo ============================================
echo   微信公众号推文插件 - 一键配置
echo   密钥只填在这台电脑上，不要发到聊天里
echo ============================================
echo.
if not exist "WeChatPublisher.exe" (
  echo [错误] 没找到 WeChatPublisher.exe
  echo 请把本文件放进 exe 所在文件夹，再双击运行。
  pause
  exit /b 1
)
echo 第 1 步：把这台机器的公网 IP 加进公众号 API IP 白名单
echo 正在查询公网 IP...
powershell -NoProfile -Command "try { (Invoke-RestMethod -Uri 'https://api.ipify.org' -TimeoutSec 10) } catch { '查询失败，请在浏览器搜索 ip 查看' }"
echo.
echo 打开微信开发者平台 developers.weixin.qq.com/platform
echo 用管理员微信扫码 -^> 我的业务 -^> 公众号 -^> API IP 白名单
echo 把上面显示的 IP 加进去。家里宽带 IP 会变，变了要重新加；
echo 放腾讯云服务器上跑就没这个问题。
echo.
pause
echo.
echo 第 2 步：填密钥（直接回车 = 跳过，保留已有的）
echo DeepSeek API Key 在 platform.deepseek.com 创建
echo 公众号 AppID / AppSecret 在开发者平台 -^> 基础信息 -^> 开发密钥
echo.
set /p DSKEY=DeepSeek API Key:
if not "%DSKEY%"=="" (
  setx DEEPSEEK_API_KEY "%DSKEY%" >nul
  set "DEEPSEEK_API_KEY=%DSKEY%"
  echo 已保存 DEEPSEEK_API_KEY
)
set /p APPID=公众号 AppID（wx 开头）:
if not "%APPID%"=="" (
  setx WECHAT_APPID "%APPID%" >nul
  set "WECHAT_APPID=%APPID%"
  echo 已保存 WECHAT_APPID
)
set /p APPSECRET=公众号 AppSecret:
if not "%APPSECRET%"=="" (
  setx WECHAT_APPSECRET "%APPSECRET%" >nul
  set "WECHAT_APPSECRET=%APPSECRET%"
  echo 已保存 WECHAT_APPSECRET
)
echo.
echo 第 3 步：测试微信连接...
"WeChatPublisher.exe" --check
if errorlevel 1 (
  echo.
  echo [连接失败] 常见原因：
  echo   40164 = 公网 IP 没加白名单，或 IP 已变化
  echo   40125 / 40013 = AppSecret 或 AppID 填错
  echo 改好后重新双击本文件即可，不用重填已保存的密钥。
  pause
  exit /b 1
)
echo.
echo 第 4 步：设置开机自动常驻（每天到各账号时间自动推草稿）
set /p AUTOSTART=创建开机自启任务？输入 Y 确认，其他键跳过:
if /i "%AUTOSTART%"=="Y" (
  schtasks /create /tn "WeChatPublisher" /tr "\"%~dp0WeChatPublisher.exe\" --daemon" /sc onlogon /f
  echo 已创建。注意：到点时电脑要开着且没休眠，否则当天会错过。
  set /p STARTNOW=现在就启动常驻模式？输入 Y 确认:
  if /i "!STARTNOW!"=="Y" start "WeChatPublisher" /min "%~dp0WeChatPublisher.exe" --daemon
)
echo.
echo ============================================
echo   配置完成！
echo   「免费好用软件」每天 20:00 自动推到草稿箱，
echo   你打开公众号后台点一下「发表」就行。
echo   想立刻试一篇：双击 exe 打开面板，点生成/推送。
echo   其他账号在面板顶部「新建账号」添加，
echo   密钥后缀填 2、3... 环境变量对应 WECHAT_APPID_2 等。
echo ============================================
pause
