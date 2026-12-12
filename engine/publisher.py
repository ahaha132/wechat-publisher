# -*- coding: utf-8 -*-
"""微信公众号每日推文核心引擎（仅标准库；封面生成可选 Pillow）。

链路：DeepSeek 生成 -> 微信 HTML 排版 -> 封面永久素材 -> 草稿箱 ->（可选）发布。
密钥只从环境变量读取，绝不写入 config.json：
  DEEPSEEK_API_KEY / WECHAT_APPID / WECHAT_APPSECRET
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import html as _html
import json
import os
import re
import sys
import urllib.error
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

# 打包成 exe 后，配置/历史/输出都放在 exe 同目录，方便多账号随时改
ROOT = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent.parent)
CONFIG_PATH = ROOT / "config.json"
ACCOUNTS_PATH = ROOT / "accounts.json"
APP_SETTINGS_PATH = ROOT / "app_settings.json"
KEYS_PATH = ROOT / "keys.local.json"  # 设置里填的密钥存这里，切勿外发
HISTORY_PATH = ROOT / "history.json"
OUTPUT_DIR = ROOT / "output"

PUBLISH_MODES = {
    "preview": "仅生成本地预览",
    "draft": "推送到草稿箱（推荐）",
    "publish": "草稿 + 自动发布",
}

ERROR_HINTS = {
    40164: "调用机器的公网 IP 不在公众号 IP 白名单里。把报错里显示的 IP 加到开发者平台的 API IP 白名单后重试。",
    48001: "接口未授权：个人主体/未认证账号通常不能用 API 直接发布，只能进草稿箱后手动点发表；企业主体已认证账号才可全自动发布。",
    40001: "access_token 无效或 AppSecret 不对，检查环境变量 WECHAT_APPID / WECHAT_APPSECRET。",
    40125: "AppSecret 不正确，检查环境变量 WECHAT_APPSECRET（不要把密钥发到聊天里）。",
    45009: "接口调用次数超限，今天先停一停，明天再试。",
    53503: "发布审核未通过，请到公众号后台查看原因，改完再发。",
}


# ---------------------------------------------------------------- 应用设置与密钥
APP_VERSION = "0.3.6"
APP_SETTING_DEFAULTS = {"ui_theme": "light", "font_size": 10, "language": "zh-CN",
                        "custom_bg": "#f0f0f0", "custom_accent": "#1a5fb4",
                        "update_url": "https://github.com/ahaha132/wechat-publisher/releases/latest/download/version.json"}  # 默认指向作者 GitHub 最新 Release


# 大模型选项：默认 DeepSeek V4 Pro，其他家都在，选了自动切换接口地址和密钥
MODEL_PRESETS = [
    ("DeepSeek V4 Pro（默认）", "deepseek-v4-pro", "https://api.deepseek.com", "DEEPSEEK_API_KEY"),
    ("DeepSeek V4 Flash", "deepseek-v4-flash", "https://api.deepseek.com", "DEEPSEEK_API_KEY"),
    ("通义千问 Qwen3", "qwen3-max", "https://dashscope.aliyuncs.com/compatible-mode/v1", "DASHSCOPE_API_KEY"),
    ("Kimi K2", "kimi-k2-0711-preview", "https://api.moonshot.cn/v1", "MOONSHOT_API_KEY"),
    ("智谱 GLM-4", "glm-4-plus", "https://open.bigmodel.cn/api/paas/v4", "ZHIPU_API_KEY"),
    ("OpenAI GPT", "gpt-4o-mini", "https://api.openai.com/v1", "OPENAI_API_KEY"),
    ("本地 Ollama", "qwen2.5:7b", "http://localhost:11434/v1", ""),
]


def resolve_model(model: str):
    """按模型名找接口地址和密钥环境变量；找不到按 DeepSeek 默认。"""
    for _label, mid, base, key_env in MODEL_PRESETS:
        if mid == model:
            return base, key_env
    low = (model or "").lower()
    if low.startswith("qwen"):
        return MODEL_PRESETS[2][2], MODEL_PRESETS[2][3]
    if low.startswith(("kimi", "moonshot")):
        return MODEL_PRESETS[3][2], MODEL_PRESETS[3][3]
    if low.startswith("glm"):
        return MODEL_PRESETS[4][2], MODEL_PRESETS[4][3]
    if low.startswith(("gpt", "o1", "o3", "o4")):
        return MODEL_PRESETS[5][2], MODEL_PRESETS[5][3]
    return MODEL_PRESETS[0][2], MODEL_PRESETS[0][3]


def load_app_settings(path: Path | None = None) -> dict:
    path = APP_SETTINGS_PATH if path is None else path
    data = dict(APP_SETTING_DEFAULTS)
    if path.exists():
        try:
            data.update({k: v for k, v in json.loads(
                path.read_text(encoding="utf-8")).items() if k in data})
        except json.JSONDecodeError:
            pass
    return data


def save_app_settings(settings: dict, path: Path | None = None) -> None:
    path = APP_SETTINGS_PATH if path is None else path
    merged = dict(APP_SETTING_DEFAULTS)
    merged.update({k: v for k, v in settings.items() if k in merged})
    path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")


def load_keys(path: Path | None = None) -> dict:
    path = KEYS_PATH if path is None else path
    if path.exists():
        try:
            return {k: str(v) for k, v in json.loads(
                path.read_text(encoding="utf-8")).items() if v}
        except json.JSONDecodeError:
            return {}
    return {}


def save_keys(keys: dict, path: Path | None = None) -> None:
    """保存设置里填的密钥到本机文件，并同步到当前进程环境变量。"""
    path = KEYS_PATH if path is None else path
    clean = {k: v.strip() for k, v in keys.items() if v and v.strip()}
    path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    for k, v in clean.items():
        os.environ[k] = v


def get_credential(name: str) -> str:
    """密钥读取顺序：环境变量优先，其次设置里保存的本机文件。"""
    return os.environ.get(name, "").strip() or load_keys().get(name, "").strip()


@dataclass
class Config:
    account_name: str = ""
    author: str = ""
    theme: str = ""                 # 公众号主题定位，必填
    audience: str = ""              # 目标读者
    tone: str = "实用、口语化、少空话"
    topics: list = field(default_factory=list)   # 选题池，一行一个
    publish_time: str = "08:30"     # 每日 HH:MM
    publish_mode: str = "draft"     # preview / draft / publish
    account_type: str = "personal_uncertified"  # personal_uncertified / certified
    deepseek_model: str = "deepseek-v4-pro"
    deepseek_base_url: str = "https://api.deepseek.com"
    word_count: int = 1100
    need_open_comment: int = 0
    credential_suffix: str = ""     # 多账号密钥后缀，如 "2" 对应 WECHAT_APPID_2

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "Config":
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
            return cls(**known)
        return cls()

    def save(self, path: Path = CONFIG_PATH) -> None:
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    def validate(self) -> list:
        problems = []
        if not self.theme.strip():
            problems.append("还没填公众号主题定位（例如：模具编程、UG/PowerMill 技巧）")
        if self.publish_mode not in PUBLISH_MODES:
            problems.append("发布模式只能是 preview / draft / publish")
        if self.account_type == "personal_uncertified" and self.publish_mode == "publish":
            problems.append("个人订阅号未认证不能 API 自动发布，请用草稿箱模式，每天到后台点发表")
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", self.publish_time or ""):
            problems.append("发布时间格式应为 HH:MM，例如 08:30")
        return problems


# ---------------------------------------------------------------- 多账号
def _safe_name(name: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff_-]+", "_", name).strip("_") or "account"


class AccountStore:
    """多个公众号账号：每个账号独立主题/选题池/发布时间/历史记录。"""

    def __init__(self, accounts: dict | None = None, active: str = ""):
        self.accounts: dict[str, Config] = accounts or {}
        self.active = active if active in self.accounts else (
            next(iter(self.accounts), ""))

    @classmethod
    def load(cls, path: Path | None = None) -> "AccountStore":
        path = ACCOUNTS_PATH if path is None else path
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            accounts = {}
            for name, cfg in (data.get("accounts") or {}).items():
                known = {k: v for k, v in cfg.items() if k in Config.__dataclass_fields__}
                accounts[name] = Config(**known)
            return cls(accounts, data.get("active", ""))
        # 迁移旧版单账号 config.json
        cfg = Config.load()
        name = cfg.account_name or "我的公众号"
        cfg.account_name = name
        return cls({name: cfg}, name)

    def save(self, path: Path | None = None) -> None:
        path = ACCOUNTS_PATH if path is None else path
        path.write_text(json.dumps({
            "active": self.active,
            "accounts": {n: asdict(c) for n, c in self.accounts.items()},
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    def current(self) -> Config:
        return self.accounts[self.active]

    def upsert(self, config: Config) -> str:
        """保存一个账号配置（按公众号名称），并设为当前账号。"""
        name = config.account_name.strip() or "未命名公众号"
        config.account_name = name
        self.accounts[name] = config
        self.active = name
        return name

    def switch(self, name: str) -> Config:
        if name not in self.accounts:
            raise KeyError(f"没有这个账号：{name}")
        self.active = name
        return self.accounts[name]

    def remove(self, name: str) -> None:
        if len(self.accounts) <= 1:
            raise ValueError("至少保留一个账号")
        self.accounts.pop(name, None)
        if self.active == name:
            self.active = next(iter(self.accounts))

    def history_path(self, name: str | None = None) -> Path:
        return ROOT / f"history-{_safe_name(name or self.active)}.json"

    def output_dir(self, name: str | None = None) -> Path:
        return OUTPUT_DIR / _safe_name(name or self.active)


@dataclass
class Article:
    title: str
    digest: str
    content_md: str
    topic: str = ""
    source: str = "deepseek"        # deepseek / local-template

    def content_html(self, account_name: str = "") -> str:
        return markdown_to_wechat_html(self.content_md, account_name)


# ---------------------------------------------------------------- 选题与历史
def load_history(path: Path | None = None) -> list:
    path = HISTORY_PATH if path is None else path
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return []
    return []


def save_history(items: list, path: Path | None = None) -> None:
    path = HISTORY_PATH if path is None else path
    path.write_text(json.dumps(items[-365:], ensure_ascii=False, indent=2), encoding="utf-8")


def pick_topic(config: Config, on_date: _dt.date, history: list) -> str:
    """按日期轮换选题池，并避开最近 14 天用过的选题。"""
    pool = [t.strip() for t in config.topics if str(t).strip()]
    if not pool:
        pool = [f"{config.theme}实用技巧", f"{config.theme}常见误区",
                f"{config.theme}新手入门", f"{config.theme}案例复盘"]
    recent = {h.get("topic") for h in history[-14:]}
    start = on_date.toordinal() % len(pool)
    for i in range(len(pool)):
        cand = pool[(start + i) % len(pool)]
        if cand not in recent:
            return cand
    return pool[start]


# ---------------------------------------------------------------- DeepSeek 生成
def _post_json(url: str, payload: dict, headers: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"HTTP {e.code}：{body}") from e


def build_prompt(config: Config, topic: str, on_date: _dt.date, history: list) -> str:
    recent_titles = "；".join(h.get("title", "") for h in history[-7:] if h.get("title")) or "无"
    return f"""你是微信公众号「{config.account_name or '未命名'}」的编辑。
公众号主题定位：{config.theme}
目标读者：{config.audience or '对该主题感兴趣的读者'}
语气：{config.tone}
今天日期：{on_date.isoformat()}，今日选题：{topic}
最近发过的标题（不要重复角度）：{recent_titles}

请写一篇约 {config.word_count} 字的公众号推文，要求：
1. 标题具体、有信息量，不标题党，不超过 32 字。
2. 正文用 Markdown：开头 2-3 句点明问题；用 3-4 个 ## 小标题分段；能列步骤就用 - 列表；结尾给一个可立刻照做的清单或一句总结。
3. 只写你确定的通用知识；不要编造具体新闻、价格、日期、人物言论或数据来源。不确定的数字宁可写成经验范围并注明因情况而异。
4. 不写广告式夸大承诺，不诱导转发/点赞，不出现“震惊”“速看”等词。
5. 摘要 digest 不超过 54 字。

只输出一个 JSON 对象，不要代码围栏，不要解释：
{{"title": "...", "digest": "...", "content_md": "..."}}"""


def parse_article_json(text: str, topic: str) -> Article:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型没有返回 JSON")
    data = json.loads(text[start:end + 1])
    title = str(data.get("title", "")).strip()[:64]
    digest = str(data.get("digest", "")).strip()[:120]
    content = str(data.get("content_md", "")).strip()
    if not title or len(content) < 200:
        raise ValueError("模型返回的标题或正文太短，请重试或换选题")
    return Article(title=title, digest=digest, content_md=content, topic=topic)


def local_template_article(config: Config, topic: str, on_date: _dt.date) -> Article:
    """没配 DeepSeek Key 时的本地兜底模板，明确标注需人工补内容。"""
    title = f"{topic}：先把这几件事做对"
    body = f"""很多朋友问{topic}，其实卡住的往往不是工具，而是顺序没排对。今天把思路捋一遍，照着检查一遍，少走弯路。

## 先确认目标
- 这次要解决的具体问题是什么，先写下来
- 判断标准是什么，做完拿什么验收

## 再按顺序动手
- 先做影响最大的那一步，不要一上来抠细节
- 每做完一步就检查一次结果，再往下走
- 遇到报错先记下原文，不要凭记忆猜

## 常见误区
- 跳过检查直接套别人的参数，条件不同结果就不同
- 一次改很多地方，出了问题不知道是哪一步的锅

## 今日清单
- 写下目标和验收标准
- 按顺序执行并逐步检查
- 把这次的经验记下来，下次直接复用

（本地模板稿：配置 DEEPSEEK_API_KEY 后会自动生成完整正文，发布前请人工补充真实案例。）"""
    return Article(title=title, digest=f"围绕{topic}，把顺序和检查点讲清楚。",
                   content_md=body, topic=topic, source="local-template")


def generate_article(config: Config, on_date: _dt.date | None = None,
                     history: list | None = None) -> Article:
    on_date = on_date or _dt.date.today()
    history = load_history() if history is None else history
    topic = pick_topic(config, on_date, history)
    _base, _key_env = resolve_model(config.deepseek_model)
    api_key = get_credential(_key_env) if _key_env else "ollama"
    if not api_key:
        return local_template_article(config, topic, on_date)
    url = _base.rstrip("/") + "/chat/completions"
    data = _post_json(url, {
        "model": config.deepseek_model,
        "messages": [
            {"role": "system", "content": "你是严谨的公众号编辑，只输出要求的 JSON。"},
            {"role": "user", "content": build_prompt(config, topic, on_date, history)},
        ],
        "temperature": 0.7,
    }, {"Authorization": f"Bearer {api_key}"})
    text = data["choices"][0]["message"]["content"]
    return parse_article_json(text, topic)


# ---------------------------------------------------------------- 微信排版
def _inline(text: str) -> str:
    text = _html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)


def markdown_to_wechat_html(md: str, account_name: str = "") -> str:
    parts = ['<section style="font-size:16px;line-height:1.8;color:#333;'
             'font-family:-apple-system,BlinkMacSystemFont,\'PingFang SC\',\'Microsoft YaHei\',sans-serif;">']
    in_list = False
    for raw in md.splitlines():
        line = raw.strip()
        if line.startswith("- ") or line.startswith("* "):
            if not in_list:
                parts.append('<ul style="margin:8px 0 16px;padding-left:22px;">')
                in_list = True
            parts.append(f'<li style="margin:6px 0;">{_inline(line[2:])}</li>')
            continue
        if in_list:
            parts.append("</ul>")
            in_list = False
        if not line:
            continue
        if line.startswith("## "):
            parts.append('<h2 style="font-size:19px;color:#1a5fb4;margin:26px 0 10px;'
                         'border-left:4px solid #1a5fb4;padding-left:10px;">'
                         f'{_inline(line[3:])}</h2>')
        elif line.startswith("# "):
            parts.append(f'<h1 style="font-size:21px;margin:20px 0 12px;">{_inline(line[2:])}</h1>')
        elif line.startswith("> "):
            parts.append('<blockquote style="margin:14px 0;padding:10px 14px;background:#f4f7fb;'
                         f'color:#555;border-left:3px solid #bcd3ee;">{_inline(line[2:])}</blockquote>')
        else:
            parts.append(f'<p style="margin:10px 0;text-align:justify;">{_inline(line)}</p>')
    if in_list:
        parts.append("</ul>")
    if account_name:
        parts.append(f'<p style="margin-top:28px;color:#999;font-size:13px;">—— { _html.escape(account_name) }</p>')
    parts.append("</section>")
    return "".join(parts)


# ---------------------------------------------------------------- 封面图
def make_cover(article: Article, account_name: str, out_path: Path) -> Path:
    """生成 900x383 封面（公众号首图比例）。需要 Pillow。"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as e:
        raise RuntimeError("生成封面需要 Pillow，请先运行 pip install pillow，"
                           "或在 examples 里放一张 cover.jpg 后重试") from e
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (900, 383))
    px = img.load()
    for y in range(383):
        for x in range(0, 900, 4):
            r = int(18 + 40 * x / 900)
            g = int(62 + 60 * (1 - y / 383))
            b = int(120 + 70 * (1 - x / 900))
            for dx in range(4):
                px[x + dx, y] = (r, g, b)
    draw = ImageDraw.Draw(img)
    font_paths = [
        "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ]
    def font(size):
        for p in font_paths:
            if Path(p).exists():
                return ImageFont.truetype(p, size)
        return ImageFont.load_default()
    # 标题按宽度折行（最多 3 行）
    title_font, lines, cur = font(46), [], ""
    for ch in article.title:
        if draw.textlength(cur + ch, font=title_font) > 780 and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    y = 383 // 2 - len(lines[:3]) * 32
    for line in lines[:3]:
        draw.text((60, y), line, font=title_font, fill=(255, 255, 255))
        y += 64
    if account_name:
        draw.text((60, 322), account_name, font=font(26), fill=(205, 226, 248))
    img.save(out_path, "JPEG", quality=90)
    return out_path


# ---------------------------------------------------------------- 微信 API
class WeChatError(RuntimeError):
    def __init__(self, code, message):
        self.code = code
        hint = ERROR_HINTS.get(code, "")
        super().__init__(f"微信接口错误 {code}：{message}" + (f"。{hint}" if hint else ""))


class WeChatClient:
    def __init__(self, appid: str = "", appsecret: str = "", env_suffix: str = ""):
        # 多账号时每个账号可用 WECHAT_APPID_2 / WECHAT_APPSECRET_2 等后缀区分
        suffix = ("_" + env_suffix) if env_suffix else ""
        self.appid = appid or get_credential(f"WECHAT_APPID{suffix}") \
            or get_credential("WECHAT_APPID")
        self.appsecret = appsecret or get_credential(f"WECHAT_APPSECRET{suffix}") \
            or get_credential("WECHAT_APPSECRET")
        self._token = ""

    def _check(self, data: dict) -> dict:
        if data.get("errcode"):
            raise WeChatError(data["errcode"], data.get("errmsg", ""))
        return data

    def access_token(self) -> str:
        if self._token:
            return self._token
        if not self.appid or not self.appsecret:
            raise RuntimeError("还没设置环境变量 WECHAT_APPID / WECHAT_APPSECRET（不要把密钥发到聊天里）")
        data = self._check(_post_json(
            "https://api.weixin.qq.com/cgi-bin/stable_token",
            {"grant_type": "client_credential", "appid": self.appid,
             "secret": self.appsecret, "force_refresh": False}, {}))
        self._token = data["access_token"]
        return self._token

    def upload_thumb(self, image_path: Path) -> str:
        token = self.access_token()
        boundary = "----wechat" + uuid.uuid4().hex
        body = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"media\"; "
            f"filename=\"{image_path.name}\"\r\nContent-Type: image/jpeg\r\n\r\n"
        ).encode() + image_path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(
            f"https://api.weixin.qq.com/cgi-bin/material/add_material?access_token={token}&type=image",
            data=body, method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = self._check(json.loads(resp.read().decode("utf-8")))
        return data["media_id"]

    def add_draft(self, config: Config, article: Article, thumb_media_id: str) -> str:
        token = self.access_token()
        payload = {"articles": [{
            "title": article.title,
            "author": config.author or config.account_name,
            "digest": article.digest,
            "content": article.content_html(config.account_name),
            "content_source_url": "",
            "thumb_media_id": thumb_media_id,
            "need_open_comment": int(config.need_open_comment),
            "only_fans_can_comment": 0,
        }]}
        data = self._check(_post_json(
            f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}", payload, {}))
        return data["media_id"]

    def publish_draft(self, draft_media_id: str) -> str:
        token = self.access_token()
        data = self._check(_post_json(
            f"https://api.weixin.qq.com/cgi-bin/freepublish/submit?access_token={token}",
            {"media_id": draft_media_id}, {}))
        return data.get("publish_id", "")


# ---------------------------------------------------------------- 每日任务
def run_once(config: Config, on_date: _dt.date | None = None,
             client: WeChatClient | None = None, force: bool = False,
             history_path: Path | None = None, output_dir: Path | None = None) -> dict:
    """跑一次当日任务。同一天重复运行默认跳过，防止重复推文。"""
    on_date = on_date or _dt.date.today()
    problems = config.validate()
    if problems:
        raise ValueError("；".join(problems))
    history = load_history(history_path)
    if not force and any(h.get("date") == on_date.isoformat() and h.get("status") != "preview"
                         for h in history):
        return {"status": "skipped", "reason": f"{on_date} 已经处理过，避免重复推文"}
    article = generate_article(config, on_date, history)
    out_dir = output_dir or OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = on_date.isoformat()
    (out_dir / f"{stamp}.md").write_text(
        f"# {article.title}\n\n> {article.digest}\n\n{article.content_md}\n", encoding="utf-8")
    (out_dir / f"{stamp}.html").write_text(
        article.content_html(config.account_name), encoding="utf-8")
    cover = make_cover(article, config.account_name, out_dir / f"{stamp}-cover.jpg")
    result = {"status": "preview", "date": stamp, "title": article.title,
              "topic": article.topic, "source": article.source, "cover": str(cover)}
    if config.publish_mode in ("draft", "publish"):
        client = client or WeChatClient(env_suffix=config.credential_suffix)
        thumb_id = client.upload_thumb(cover)
        draft_id = client.add_draft(config, article, thumb_id)
        result.update(status="draft", draft_media_id=draft_id)
        if config.publish_mode == "publish":
            result["publish_id"] = client.publish_draft(draft_id)
            result["status"] = "published"
    history.append({**result, "digest": article.digest,
                    "fingerprint": hashlib.sha1(article.title.encode()).hexdigest()[:12]})
    save_history(history, history_path)
    return result


# ---------------------------------------------------------------- 自动更新
def _version_tuple(v: str) -> tuple:
    parts = []
    for x in re.split(r"[.\-_]", str(v).strip().lstrip("vV")):
        parts.append(int(x) if x.isdigit() else 0)
    return tuple(parts) or (0,)


def is_newer(remote: str, local: str = APP_VERSION) -> bool:
    return _version_tuple(remote) > _version_tuple(local)


def check_update(update_url: str, timeout: int = 15) -> dict | None:
    """拉取 version.json，有新版本返回其内容，否则 None。
    version.json 格式：{"version":"0.4.0","download_url":"https://.../WeChatPublisher-v0.4.0-exe.zip",
    "sha256":"...","notes":"更新说明"}"""
    if not update_url.strip():
        return None
    req = urllib.request.Request(update_url.strip(),
                                 headers={"User-Agent": f"WeChatPublisher/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if is_newer(data.get("version", "0")) and data.get("download_url"):
        return data
    return None


def download_update(info: dict, dest_dir: Path | None = None) -> Path:
    """下载更新包并校验 SHA256（version.json 里给了才校验）。"""
    dest_dir = dest_dir or (ROOT / "update_tmp")
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = info["download_url"].rstrip("/").split("/")[-1] or "update.zip"
    dest = dest_dir / name
    req = urllib.request.Request(info["download_url"],
                                 headers={"User-Agent": f"WeChatPublisher/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=300) as resp, open(dest, "wb") as f:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            f.write(chunk)
    expected = (info.get("sha256") or "").strip().lower()
    if expected:
        actual = hashlib.sha256(dest.read_bytes()).hexdigest()
        if actual != expected:
            dest.unlink(missing_ok=True)
            raise RuntimeError("更新包校验失败（SHA256 不一致），已删除，请重新下载")
    return dest
