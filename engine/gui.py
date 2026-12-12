# -*- coding: utf-8 -*-
"""微信公众号每日推文插件面板 v0.3.6。

布局：顶部账号切换 + 设置按钮；主区三个标签页（推文编辑 / 公众号定位 / 选题池）。
设置窗口：密钥设置 / 每日发布 / 外观与语言（主题、字体大小、语言）。
"""
import datetime as dt
import os
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, messagebox, simpledialog, ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publisher import (  # noqa: E402
    APP_VERSION, MODEL_PRESETS, PUBLISH_MODES, ROOT, AccountStore, Article, Config,
    WeChatClient, check_update, download_update, generate_article,
    get_credential, load_app_settings, load_history, load_keys, run_once,
    save_app_settings, save_keys)

THEMES = {
    "light": {"bg": "#f0f0f0", "surface": "#ffffff", "text": "#222222",
              "muted": "#777777", "accent": "#1a5fb4", "log_bg": "#f6f8fb"},
    "dark": {"bg": "#2b2b2b", "surface": "#3a3a3a", "text": "#eeeeee",
             "muted": "#aaaaaa", "accent": "#4da3ff", "log_bg": "#333333"},
    "blue": {"bg": "#e8f0f7", "surface": "#ffffff", "text": "#16324f",
             "muted": "#5b7a99", "accent": "#1a5fb4", "log_bg": "#eef5fc"},
    "green": {"bg": "#e9f5ec", "surface": "#ffffff", "text": "#1d3a26",
              "muted": "#5f8268", "accent": "#1e9e5a", "log_bg": "#f0faf2"},
}
THEME_LABELS = {"light": "浅色", "dark": "深色", "blue": "蓝色", "green": "绿色", "custom": "自定义颜色"}
LANGUAGES = {"zh-CN": "简体中文", "en": "English"}

I18N = {
    "zh-CN": {
        "title": "微信公众号每日推文", "current_account": "当前账号",
        "new_account": "新建账号", "delete_account": "删除当前账号",
        "settings": "⚙ 设置", "tab_edit": "推文编辑", "tab_profile": "公众号定位",
        "tab_topics": "选题池", "generate": "生成今日推文", "to_draft": "推送到草稿箱",
        "publish_now": "立即自动发布", "check_conn": "测试微信连接", "save": "保存配置",
        "article_title": "标题", "digest": "摘要", "body": "正文预览（可直接改）",
        "log": "日志", "account_name": "公众号名称", "author": "作者署名",
        "theme": "主题定位 *", "audience": "目标读者", "tone": "语气",
        "topics_hint": "一行一个选题，按天轮换，避开最近 14 天用过的",
        "set_keys": "密钥设置", "set_publish": "每日发布", "set_appearance": "外观与语言",
        "ui_theme": "界面主题", "font_size": "字体大小", "language": "语言",
        "publish_time": "发布时间 HH:MM", "publish_mode": "发布模式",
        "account_type": "账号类型", "model": "大模型（默认 DeepSeek）",
        "key_suffix": "密钥后缀（多账号）", "save_settings": "保存设置",
        "close": "关闭", "personal": "个人订阅号（未认证）",
        "certified": "企业/个体户或服务号（已认证）",
    },
    "en": {
        "title": "WeChat Daily Publisher", "current_account": "Account",
        "new_account": "New account", "delete_account": "Delete account",
        "settings": "⚙ Settings", "tab_edit": "Article", "tab_profile": "Profile",
        "tab_topics": "Topics", "generate": "Generate today", "to_draft": "Push to drafts",
        "publish_now": "Publish now", "check_conn": "Test connection", "save": "Save",
        "article_title": "Title", "digest": "Digest", "body": "Body (editable)",
        "log": "Log", "account_name": "Account name", "author": "Author",
        "theme": "Theme *", "audience": "Audience", "tone": "Tone",
        "topics_hint": "One topic per line, rotated daily",
        "set_keys": "API Keys", "set_publish": "Daily Publishing",
        "set_appearance": "Appearance & Language",
        "ui_theme": "UI theme", "font_size": "Font size", "language": "Language",
        "publish_time": "Time HH:MM", "publish_mode": "Mode",
        "account_type": "Account type", "model": "Model (DeepSeek default)",
        "key_suffix": "Key suffix (multi-account)", "save_settings": "Save settings",
        "close": "Close", "personal": "Personal (uncertified)",
        "certified": "Certified business/service",
    },
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.app_settings = load_app_settings()
        self.store = AccountStore.load()
        self.config_data = self.store.current()
        self.article: Article | None = None
        self.title("微信公众号每日推文插件 v0.3.6")
        self.geometry("1240x920")
        self.minsize(1080, 720)
        self._install_context_menus()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._build_all()
        if self.app_settings.get("update_url"):
            self.after(1500, lambda: self._check_update(silent=True))
        if os.environ.get("WECHAT_PLUGIN_DEMO") == "1":
            self._fill_demo()

    # ------------------------------------------------------------ 右键菜单
    def _install_context_menus(self):
        """给所有输入框/文本框加右键菜单：剪切、复制、粘贴、全选。"""
        for cls in ("TEntry", "Entry", "Text"):
            self.bind_class(cls, "<Button-3>", self._show_context_menu)
            self.bind_class(cls, "<Control-Button-1>", self._show_context_menu)

    def _show_context_menu(self, event):
        widget = event.widget
        widget.focus_set()
        menu = tk.Menu(widget, tearoff=0, font=self.font)
        menu.add_command(label="剪切", accelerator="Ctrl+X",
                         command=lambda: widget.event_generate("<<Cut>>"))
        menu.add_command(label="复制", accelerator="Ctrl+C",
                         command=lambda: widget.event_generate("<<Copy>>"))
        menu.add_command(label="粘贴", accelerator="Ctrl+V",
                         command=lambda: widget.event_generate("<<Paste>>"))
        menu.add_separator()
        menu.add_command(label="全选", accelerator="Ctrl+A",
                         command=lambda: self._select_all(widget))
        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    @staticmethod
    def _select_all(widget):
        try:
            widget.selection_range(0, "end")          # Entry
            widget.icursor("end")
        except tk.TclError:
            widget.tag_add("sel", "1.0", "end-1c")    # Text
            widget.mark_set("insert", "1.0")

    # ------------------------------------------------------------ 基础
    @property
    def t(self):
        return I18N.get(self.app_settings["language"], I18N["zh-CN"])

    @property
    def palette(self):
        if self.app_settings.get("ui_theme") == "custom":
            pal = dict(THEMES["light"])
            pal["bg"] = self.app_settings.get("custom_bg", pal["bg"])
            pal["accent"] = self.app_settings.get("custom_accent", pal["accent"])
            pal["log_bg"] = pal["bg"]
            return pal
        return THEMES.get(self.app_settings["ui_theme"], THEMES["light"])

    @property
    def font(self):
        return ("Microsoft YaHei UI", int(self.app_settings["font_size"]))

    @property
    def font_bold(self):
        return ("Microsoft YaHei UI", int(self.app_settings["font_size"]), "bold")

    def _style(self):
        pal = self.palette
        self.configure(background=pal["bg"])
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", font=self.font, background=pal["bg"], foreground=pal["text"])
        style.configure("TFrame", background=pal["bg"])
        style.configure("TLabel", background=pal["bg"], foreground=pal["text"])
        style.configure("Muted.TLabel", background=pal["bg"], foreground=pal["muted"])
        style.configure("Accent.TButton", foreground="white", background=pal["accent"],
                        padding=(14, 8), font=self.font)
        style.map("Accent.TButton", background=[("active", pal["accent"])])
        style.configure("TButton", font=self.font, padding=(10, 6))
        style.configure("TEntry", font=self.font, fieldbackground=pal["surface"],
                        foreground=pal["text"])
        style.configure("TCombobox", font=self.font, fieldbackground=pal["surface"],
                        foreground=pal["text"])
        style.configure("TNotebook", background=pal["bg"])
        style.configure("TNotebook.Tab", font=self.font_bold, padding=(18, 8))
        style.configure("TLabelframe", background=pal["bg"])
        style.configure("TLabelframe.Label", font=self.font_bold, foreground=pal["accent"],
                        background=pal["bg"])

    def _text_widget(self, parent, height, log=False):
        pal = self.palette
        return tk.Text(parent, font=self.font, wrap="word", height=height,
                       background=pal["log_bg"] if log else pal["surface"],
                       foreground=pal["text"], insertbackground=pal["text"])

    # ------------------------------------------------------------ 布局
    def _build_all(self, keep_article=None):
        for child in self.winfo_children():
            child.destroy()
        self._style()
        t = self.t

        top = ttk.Frame(self, padding=(14, 10, 14, 4))
        top.pack(fill="x")
        ttk.Label(top, text=t["title"],
                  font=("Microsoft YaHei UI", int(self.app_settings["font_size"]) + 6,
                        "bold")).pack(side="left")
        ttk.Button(top, text=t["settings"], command=self.open_settings).pack(side="right")
        ttk.Button(top, text="检查更新",
                   command=lambda: self._check_update()).pack(side="right", padx=(0, 8))
        self.key_label = ttk.Label(top, text="")
        self.key_label.pack(side="right", padx=(0, 14))

        acct = ttk.Frame(self, padding=(14, 2, 14, 8))
        acct.pack(fill="x")
        ttk.Label(acct, text=t["current_account"], font=self.font_bold).pack(
            side="left", padx=(0, 8))
        self.account_var = tk.StringVar(value=self.store.active)
        self.account_box = ttk.Combobox(acct, textvariable=self.account_var, state="readonly",
                                        values=list(self.store.accounts), width=28)
        self.account_box.pack(side="left", padx=(0, 8))
        self.account_box.bind("<<ComboboxSelected>>", self.on_switch_account)
        ttk.Button(acct, text=t["new_account"], command=self.on_new_account).pack(
            side="left", padx=(0, 8))
        ttk.Button(acct, text=t["delete_account"], command=self.on_delete_account).pack(side="left")
        ttk.Label(acct, text="每个账号独立主题、选题池、发布时间和历史记录",
                  style="Muted.TLabel").pack(side="left", padx=(12, 0))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.tab_edit = ttk.Frame(notebook, padding=12)
        self.tab_profile = ttk.Frame(notebook, padding=12)
        self.tab_topics = ttk.Frame(notebook, padding=12)
        notebook.add(self.tab_edit, text=t["tab_edit"])
        notebook.add(self.tab_profile, text=t["tab_profile"])
        notebook.add(self.tab_topics, text=t["tab_topics"])

        self.vars = {}
        self._build_edit_tab()
        self._build_profile_tab()
        self._build_topics_tab()
        self._load_into_fields(self.config_data, keep_article=keep_article)
        self._mark_saved()
        self._refresh_key_status()

    def _build_edit_tab(self):
        t, tab = self.t, self.tab_edit
        btns = ttk.Frame(tab)
        btns.pack(fill="x", pady=(0, 10))
        ttk.Button(btns, text=t["generate"], style="Accent.TButton",
                   command=self.on_generate).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text=t["to_draft"],
                   command=lambda: self.on_run("draft")).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text=t["publish_now"],
                   command=lambda: self.on_run("publish")).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text=t["check_conn"], command=self.on_check).pack(side="left", padx=(0, 8))
        ttk.Button(btns, text=t["save"], command=self.on_save).pack(side="left")
        ttk.Label(tab, text=t["article_title"]).pack(anchor="w")
        self.title_var = tk.StringVar()
        ttk.Entry(tab, textvariable=self.title_var, font=self.font_bold).pack(fill="x", pady=(2, 8))
        ttk.Label(tab, text=t["digest"]).pack(anchor="w")
        self.digest_var = tk.StringVar()
        ttk.Entry(tab, textvariable=self.digest_var).pack(fill="x", pady=(2, 8))
        ttk.Label(tab, text=t["body"]).pack(anchor="w")
        self.body_text = self._text_widget(tab, height=20)
        self.body_text.pack(fill="both", expand=True, pady=(2, 8))
        ttk.Label(tab, text=t["log"]).pack(anchor="w")
        self.log_text = self._text_widget(tab, height=6, log=True)
        self.log_text.pack(fill="x", pady=(2, 0))
        self.log("个人订阅号未认证：每天自动生成并推草稿箱，到后台点一下发表即可。")

    def _field(self, parent, key, label, row):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=6, padx=(0, 12))
        var = tk.StringVar()
        self.vars[key] = var
        ttk.Entry(parent, textvariable=var, width=72).grid(row=row, column=1, sticky="ew", pady=6)
        parent.columnconfigure(1, weight=1)
        return var

    def _build_profile_tab(self):
        t, tab = self.t, self.tab_profile
        box = ttk.LabelFrame(tab, text=t["tab_profile"], padding=16)
        box.pack(fill="x")
        self._field(box, "account_name", t["account_name"], 0)
        self._field(box, "author", t["author"], 1)
        self._field(box, "theme", t["theme"], 2)
        self._field(box, "audience", t["audience"], 3)
        self._field(box, "tone", t["tone"], 4)
        ttk.Label(tab, text="主题定位决定每天写什么；改完点「推文编辑」页的保存配置，"
                            "或在设置里保存。", style="Muted.TLabel").pack(anchor="w", pady=(12, 0))

    def _build_topics_tab(self):
        t, tab = self.t, self.tab_topics
        ttk.Label(tab, text=t["topics_hint"], style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
        self.topics_text = self._text_widget(tab, height=28)
        self.topics_text.pack(fill="both", expand=True)

    def _fill_demo(self):
        if "模具编程小助手" not in self.store.accounts:
            self.store.accounts["模具编程小助手"] = Config(
                account_name="模具编程小助手", author="模具编程小助手",
                theme="UG NX 拆电极与 PowerMill 编程技巧",
                topics=["火花位怎么留", "二次开粗顶刀排查"], publish_time="21:00",
                credential_suffix="2")
            self.account_box.config(values=list(self.store.accounts))
        self.title_var.set("Everything：电脑文件秒搜，告别翻文件夹")
        self.digest_var.set("免费小工具，输入文件名立刻出结果，找文件不用再翻半天。")
        self.body_text.insert("1.0", "文件明明在电脑里，就是找不到，这是最耽误事的小毛病。\n\n"
                                     "## 它解决什么问题\n- 输入文件名关键词，结果立刻出来\n"
                                     "- 支持按类型、大小、修改时间筛选\n\n"
                                     "## 怎么用\n- 官网下载安装，第一次会建索引，等一两分钟\n"
                                     "- 以后按快捷键打开，输入关键词就行\n\n"
                                     "## 注意\n- 只搜文件名，不搜文件内容\n"
                                     "- 下载认准官网，别下带广告的打包版")
        self.log(f"已按「{self.store.active}」预填配置。")

    # ------------------------------------------------------------ 设置窗口
    def open_settings(self):
        t = self.t
        win = tk.Toplevel(self)
        win.title(t["settings"])
        win.geometry("720x620")
        win.transient(self)
        win.grab_set()
        win.configure(background=self.palette["bg"])
        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=12, pady=12)
        tab_keys = ttk.Frame(nb, padding=16)
        tab_pub = ttk.Frame(nb, padding=16)
        tab_look = ttk.Frame(nb, padding=16)
        nb.add(tab_keys, text=t["set_keys"])
        nb.add(tab_pub, text=t["set_publish"])
        nb.add(tab_look, text=t["set_appearance"])

        cfg = self.collect_config()
        suffix = cfg.credential_suffix
        keys = load_keys()
        key_vars = {}

        def key_field(parent, label, env_name, row):
            ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=6, padx=(0, 12))
            var = tk.StringVar(value=keys.get(env_name) or os.environ.get(env_name, ""))
            key_vars[env_name] = var
            ttk.Entry(parent, textvariable=var, show="•", width=52).grid(
                row=row, column=1, sticky="ew", pady=6)
            parent.columnconfigure(1, weight=1)

        ttk.Label(tab_keys, text=f"当前账号：{cfg.account_name}"
                                 + (f"（密钥后缀 {suffix}）" if suffix else ""),
                  font=self.font_bold).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        key_field(tab_keys, "DeepSeek API Key", "DEEPSEEK_API_KEY", 1)
        key_field(tab_keys, "通义千问 Key（可选）", "DASHSCOPE_API_KEY", 11)
        key_field(tab_keys, "Kimi Key（可选）", "MOONSHOT_API_KEY", 12)
        key_field(tab_keys, "智谱 GLM Key（可选）", "ZHIPU_API_KEY", 13)
        key_field(tab_keys, "OpenAI Key（可选）", "OPENAI_API_KEY", 14)
        key_field(tab_keys, "微信开发者 AppID",
                  f"WECHAT_APPID_{suffix}" if suffix else "WECHAT_APPID", 2)
        key_field(tab_keys, "微信开发者 AppSecret",
                  f"WECHAT_APPSECRET_{suffix}" if suffix else "WECHAT_APPSECRET", 3)
        ttk.Label(tab_keys, text="密钥只保存在本机 keys.local.json（和 exe 同目录），"
                                 "不要把这个文件发给任何人。\n"
                                 "AppID/AppSecret 在微信开发者平台 → 基础信息 → 开发密钥；\n"
                                 "DeepSeek Key 在 platform.deepseek.com 创建。",
                  style="Muted.TLabel", justify="left").grid(
                      row=4, column=0, columnspan=2, sticky="w", pady=(12, 0))

        pub_vars = {}
        def pub_field(label, key, value, row):
            ttk.Label(tab_pub, text=label).grid(row=row, column=0, sticky="w", pady=6, padx=(0, 12))
            var = tk.StringVar(value=value)
            pub_vars[key] = var
            ttk.Entry(tab_pub, textvariable=var, width=40).grid(row=row, column=1, sticky="ew", pady=6)
            tab_pub.columnconfigure(1, weight=1)
            return var

        pub_field(t["publish_time"], "publish_time", cfg.publish_time, 0)
        ttk.Label(tab_pub, text=t["publish_mode"]).grid(row=1, column=0, sticky="w", pady=6)
        mode_var = tk.StringVar(value=PUBLISH_MODES.get(cfg.publish_mode, PUBLISH_MODES["draft"]))
        ttk.Combobox(tab_pub, textvariable=mode_var, state="readonly",
                     values=list(PUBLISH_MODES.values()), width=38).grid(
                         row=1, column=1, sticky="ew", pady=6)
        ttk.Label(tab_pub, text=t["account_type"]).grid(row=2, column=0, sticky="w", pady=6)
        type_var = tk.StringVar(value=t["personal"] if cfg.account_type == "personal_uncertified"
                                else t["certified"])
        ttk.Combobox(tab_pub, textvariable=type_var, state="readonly",
                     values=[t["personal"], t["certified"]], width=38).grid(
                         row=2, column=1, sticky="ew", pady=6)
        ttk.Label(tab_pub, text=t["model"]).grid(row=3, column=0, sticky="w", pady=6, padx=(0, 12))
        _labels = [m[0] for m in MODEL_PRESETS]
        _cur = next((m[0] for m in MODEL_PRESETS if m[1] == cfg.deepseek_model),
                    cfg.deepseek_model)
        model_var = tk.StringVar(value=_cur)
        pub_vars["deepseek_model"] = model_var
        ttk.Combobox(tab_pub, textvariable=model_var, values=_labels,
                     width=38).grid(row=3, column=1, sticky="ew", pady=6)
        ttk.Label(tab_pub, text="默认 DeepSeek V4 Pro；换其他家时在密钥页填对应家的 Key，"
                                "接口地址自动切换。也可以直接输入自定义模型名。",
                  style="Muted.TLabel", justify="left").grid(
                      row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        pub_field(t["key_suffix"], "credential_suffix", cfg.credential_suffix, 4)
        ttk.Label(tab_pub, text="个人未认证号只能推草稿箱；第二个账号密钥后缀填 2，"
                                "对应 WECHAT_APPID_2 等。\n常驻运行：WeChatPublisher.exe --daemon，"
                                "每个账号到自己的时间自动执行。",
                  style="Muted.TLabel", justify="left").grid(
                      row=5, column=0, columnspan=2, sticky="w", pady=(12, 0))

        look_vars = {}
        ttk.Label(tab_look, text=t["ui_theme"]).grid(row=0, column=0, sticky="w", pady=6, padx=(0, 12))
        theme_var = tk.StringVar(value=THEME_LABELS[self.app_settings["ui_theme"]])
        ttk.Combobox(tab_look, textvariable=theme_var, state="readonly",
                     values=list(THEME_LABELS.values()), width=24).grid(row=0, column=1, sticky="w")
        ttk.Label(tab_look, text=t["font_size"]).grid(row=1, column=0, sticky="w", pady=6)
        font_var = tk.StringVar(value=str(self.app_settings["font_size"]))
        ttk.Combobox(tab_look, textvariable=font_var, state="readonly",
                     values=["9", "10", "11", "12", "14"], width=24).grid(row=1, column=1, sticky="w")
        ttk.Label(tab_look, text=t["language"]).grid(row=2, column=0, sticky="w", pady=6)
        lang_var = tk.StringVar(value=LANGUAGES[self.app_settings["language"]])
        ttk.Combobox(tab_look, textvariable=lang_var, state="readonly",
                     values=list(LANGUAGES.values()), width=24).grid(row=2, column=1, sticky="w")

        custom_bg_var = tk.StringVar(value=self.app_settings.get("custom_bg", "#f0f0f0"))
        custom_accent_var = tk.StringVar(
            value=self.app_settings.get("custom_accent", "#1a5fb4"))
        ttk.Label(tab_look, text="自定义颜色").grid(row=3, column=0, sticky="w", pady=6)
        color_row = ttk.Frame(tab_look)
        color_row.grid(row=3, column=1, sticky="w", pady=6)
        def pick_color(var, title):
            _rgb, hexv = colorchooser.askcolor(color=var.get(), title=title, parent=win)
            if hexv:
                var.set(hexv)
                theme_var.set(THEME_LABELS["custom"])
        bg_btn = tk.Button(color_row, text="背景色", width=10,
                           command=lambda: pick_color(custom_bg_var, "选背景色"))
        bg_btn.pack(side="left")
        accent_btn = tk.Button(color_row, text="主题色", width=10,
                               command=lambda: pick_color(custom_accent_var, "选主题色"))
        accent_btn.pack(side="left", padx=8)
        def _sync_color_btns(*_a):
            bg_btn.configure(bg=custom_bg_var.get())
            accent_btn.configure(bg=custom_accent_var.get(), fg="white")
        custom_bg_var.trace_add("write", _sync_color_btns)
        custom_accent_var.trace_add("write", _sync_color_btns)
        _sync_color_btns()

        ttk.Label(tab_look, text="软件更新", font=self.font_bold).grid(
            row=4, column=0, sticky="w", pady=(20, 6))
        ttk.Label(tab_look, text=f"当前版本 v{APP_VERSION}").grid(
            row=5, column=0, sticky="w", pady=6)
        ttk.Label(tab_look, text="更新地址").grid(row=6, column=0, sticky="w", pady=6, padx=(0, 12))
        update_url_var = tk.StringVar(value=self.app_settings.get("update_url", ""))
        ttk.Entry(tab_look, textvariable=update_url_var, width=52).grid(
            row=6, column=1, sticky="ew", pady=6)
        tab_look.columnconfigure(1, weight=1)
        ttk.Button(tab_look, text="检查更新",
                   command=lambda: self._check_update(
                       url=update_url_var.get().strip())).grid(
                           row=7, column=1, sticky="w", pady=6)
        ttk.Label(tab_look, text="填 version.json 的网址（放 GitHub/Gitee/腾讯云服务器均可），"
                                 "\n保存后每次启动自动检查，有新版弹窗确认再更新。",
                  style="Muted.TLabel", justify="left").grid(
                      row=8, column=0, columnspan=2, sticky="w", pady=(6, 0))

        btns = ttk.Frame(win, padding=(12, 0, 12, 12))
        btns.pack(fill="x")

        def do_save():
            # 密钥
            merged = load_keys()
            merged.update({k: v.get() for k, v in key_vars.items()})
            save_keys(merged)
            # 每日发布 -> 当前账号配置
            cfg2 = self.collect_config()
            cfg2.publish_time = pub_vars["publish_time"].get().strip()
            cfg2.publish_mode = next(k for k, v in PUBLISH_MODES.items() if v == mode_var.get())
            cfg2.account_type = ("personal_uncertified" if type_var.get() == t["personal"]
                                 else "certified")
            _mv = pub_vars["deepseek_model"].get().strip()
            cfg2.deepseek_model = next(
                (m[1] for m in MODEL_PRESETS if m[0] == _mv), _mv) or "deepseek-v4-pro"
            cfg2.credential_suffix = pub_vars["credential_suffix"].get().strip()
            problems = cfg2.validate()
            if problems:
                messagebox.showwarning("还差一点", "；".join(problems), parent=win)
                return
            self.store.upsert(cfg2)
            self.store.save()
            self.config_data = cfg2
            # 外观与语言
            self.app_settings = {
                "ui_theme": next(k for k, v in THEME_LABELS.items() if v == theme_var.get()),
                "font_size": int(font_var.get()),
                "language": next(k for k, v in LANGUAGES.items() if v == lang_var.get()),
                "update_url": update_url_var.get().strip(),
                "custom_bg": custom_bg_var.get(),
                "custom_accent": custom_accent_var.get(),
            }
            save_app_settings(self.app_settings)
            keep = (self.title_var.get(), self.digest_var.get(),
                    self.body_text.get("1.0", "end-1c"))
            win.destroy()
            self._build_all(keep_article=keep)
            self.log("设置已保存：密钥、每日发布、主题/字体/语言已生效。")

        ttk.Button(btns, text=t["save_settings"], style="Accent.TButton",
                   command=do_save).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text=t["close"], command=win.destroy).pack(side="right")

    # ------------------------------------------------------------ 数据
    def log(self, msg):
        self.log_text.insert("end", f"[{dt.datetime.now():%H:%M:%S}] {msg}\n")
        self.log_text.see("end")

    def _refresh_key_status(self):
        suffix = self.config_data.credential_suffix
        has_ds = bool(get_credential("DEEPSEEK_API_KEY"))
        has_wx = bool(get_credential(f"WECHAT_APPID_{suffix}" if suffix else "WECHAT_APPID"))
        self.key_label.config(
            text=f"DeepSeek Key：{'已设置' if has_ds else '未设置'}    "
                 f"微信密钥：{'已设置' if has_wx else '未设置'}")

    def collect_config(self) -> Config:
        old = self.config_data
        return Config(
            account_name=self.vars["account_name"].get().strip(),
            author=self.vars["author"].get().strip(),
            theme=self.vars["theme"].get().strip(),
            audience=self.vars["audience"].get().strip(),
            tone=self.vars["tone"].get().strip() or "实用、口语化、少空话",
            topics=[x.strip() for x in self.topics_text.get("1.0", "end").splitlines() if x.strip()],
            publish_time=old.publish_time, publish_mode=old.publish_mode,
            account_type=old.account_type, deepseek_model=old.deepseek_model,
            deepseek_base_url=old.deepseek_base_url, word_count=old.word_count,
            need_open_comment=old.need_open_comment,
            credential_suffix=old.credential_suffix,
        )

    def _load_into_fields(self, cfg, keep_article=None):
        self.config_data = cfg
        for k in ("account_name", "author", "theme", "audience", "tone"):
            self.vars[k].set(getattr(cfg, k))
        self.topics_text.delete("1.0", "end")
        self.topics_text.insert("1.0", "\n".join(cfg.topics))
        if keep_article:
            title, digest, body = keep_article
            self.title_var.set(title)
            self.digest_var.set(digest)
            self.body_text.delete("1.0", "end")
            self.body_text.insert("1.0", body)
        else:
            self.title_var.set("")
            self.digest_var.set("")
            self.body_text.delete("1.0", "end")
            self.article = None
        self._mark_saved()

    # ------------------------------------------------------------ 自动更新
    def _check_update(self, silent=False, url=None):
        url = url if url is not None else self.app_settings.get("update_url", "")
        if not url:
            if not silent:
                messagebox.showinfo("检查更新", "还没填更新地址。\n"
                                    "在设置 → 外观与语言 → 软件更新里填 version.json 的网址。")
            return

        def work():
            try:
                info = check_update(url)
            except Exception:  # noqa: BLE001 - 拉不到更新信息就是最新版
                if not silent:
                    self.after(0, lambda: messagebox.showinfo(
                        "检查更新", f"已经是最新版 v{APP_VERSION}。"))
                return
            if not info:
                if not silent:
                    self.after(0, lambda: messagebox.showinfo(
                        "检查更新", f"已经是最新版 v{APP_VERSION}。"))
                return
            self.after(0, lambda: self._offer_update(info))
        self._busy(work)

    def _offer_update(self, info):
        notes = info.get("notes") or ""
        if not messagebox.askyesno(
                "有新版本",
                f"发现新版本 v{info['version']}（当前 v{APP_VERSION}）。\n"
                + (f"\n{notes}\n" if notes else "")
                + "\n现在下载并自动更新？更新后软件会自动重启，"
                  "账号配置和密钥不会丢。"):
            return
        self.log(f"正在下载 v{info['version']} 更新包…")

        def work():
            try:
                pkg = download_update(info)
                self.after(0, lambda: self._install_update(pkg))
            except Exception as e:  # noqa: BLE001
                self.after(0, lambda: messagebox.showwarning("更新失败", str(e)))
        self._busy(work)

    def _install_update(self, pkg):
        import zipfile
        if not getattr(sys, "frozen", False):
            self.log(f"源码模式：更新包已下载到 {pkg}，手动解压覆盖即可。")
            messagebox.showinfo("更新包已下载", f"已下载到：\n{pkg}\n解压覆盖旧文件即可。")
            return
        try:
            with zipfile.ZipFile(pkg) as z:
                exe_name = next(n for n in z.namelist()
                                if n.lower().endswith("wechatpublisher.exe"))
                new_exe = ROOT / "update_tmp" / "WeChatPublisher.new.exe"
                new_exe.write_bytes(z.read(exe_name))
        except Exception as e:  # noqa: BLE001
            messagebox.showwarning("更新失败", f"更新包里没找到 exe：{e}")
            return
        current = Path(sys.executable).resolve()
        bat = ROOT / "update_tmp" / "apply_update.bat"
        bat.write_text(
            "@echo off\r\n"
            "timeout /t 2 /nobreak >nul\r\n"
            f'copy /y "{new_exe}" "{current}" >nul\r\n'
            f'start "" "{current}"\r\n'
            'del "%~f0"\r\n', encoding="gbk")
        os.startfile(str(bat))  # noqa: S606 - Windows 上启动更新脚本
        self.destroy()

    # ------------------------------------------------------------ 关闭询问
    def _snapshot(self):
        cfg = self.collect_config()
        return (cfg.account_name, cfg.author, cfg.theme, cfg.audience, cfg.tone,
                tuple(cfg.topics), cfg.publish_time, cfg.publish_mode,
                cfg.account_type, cfg.deepseek_model, cfg.credential_suffix,
                self.title_var.get(), self.digest_var.get(),
                self.body_text.get("1.0", "end-1c"))

    def _mark_saved(self):
        self._saved_snapshot = self._snapshot()

    def on_close(self):
        """关闭时若有未保存修改，主动询问是否保存。"""
        try:
            dirty = self._snapshot() != getattr(self, "_saved_snapshot", None)
        except Exception:
            dirty = False
        if not dirty:
            self.destroy()
            return
        answer = messagebox.askyesnocancel(
            "保存修改？",
            "当前页面有未保存的修改（定位/选题池/推文内容）。\n\n"
            "是 = 保存后关闭\n否 = 不保存直接关闭\n取消 = 留在当前页面")
        if answer is None:      # 取消
            return
        if answer:              # 保存
            self.on_save()
        self.destroy()

    # ------------------------------------------------------------ 动作
    def on_save(self):
        cfg = self.collect_config()
        name = self.store.upsert(cfg)
        self.store.save()
        self.config_data = cfg
        self.account_var.set(name)
        self.account_box.config(values=list(self.store.accounts))
        self._mark_saved()
        self.log(f"账号「{name}」配置已保存（定位与选题池）。")

    def on_switch_account(self, _event=None):
        self.store.upsert(self.collect_config())
        name = self.account_var.get()
        cfg = self.store.switch(name)
        self.store.save()
        self._load_into_fields(cfg)
        self._mark_saved()
        self._refresh_key_status()
        self.log(f"已切换到账号「{name}」：主题「{cfg.theme or '未填写'}」，"
                 f"每天 {cfg.publish_time} 推草稿。")

    def on_new_account(self):
        name = simpledialog.askstring("新建账号", "新公众号名称：", parent=self)
        if not name or not name.strip():
            return
        name = name.strip()
        if name in self.store.accounts:
            messagebox.showwarning("已存在", f"账号「{name}」已经有了，直接切换过去就行。")
            return
        self.store.upsert(self.collect_config())
        cfg = Config(account_name=name, author=name)
        self.store.upsert(cfg)
        self.store.save()
        self.account_var.set(name)
        self.account_box.config(values=list(self.store.accounts))
        self._load_into_fields(cfg)
        self.log(f"已新建账号「{name}」，去「公众号定位」和「选题池」填内容，"
                 "密钥在右上角设置里填。")

    def on_delete_account(self):
        name = self.store.active
        if not messagebox.askyesno("删除账号", f"确定删除账号「{name}」的配置吗？历史记录文件会保留。"):
            return
        try:
            self.store.remove(name)
        except ValueError as e:
            messagebox.showwarning("不能删", str(e))
            return
        self.store.save()
        self.account_var.set(self.store.active)
        self.account_box.config(values=list(self.store.accounts))
        self._load_into_fields(self.store.current())
        self.log(f"已删除账号「{name}」，当前账号「{self.store.active}」。")

    def _busy(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def on_generate(self):
        cfg = self.collect_config()
        problems = cfg.validate()
        if problems:
            messagebox.showwarning("还差一点", "；".join(problems))
            return
        self.log("正在生成今日推文…")

        def work():
            try:
                art = generate_article(cfg, dt.date.today(),
                                       load_history(self.store.history_path()))
                self.after(0, lambda: self._show_article(art))
            except Exception as e:  # noqa: BLE001
                self.after(0, lambda: self.log(f"生成失败：{e}"))
        self._busy(work)

    def _show_article(self, art: Article):
        self.article = art
        self.title_var.set(art.title)
        self.digest_var.set(art.digest)
        self.body_text.delete("1.0", "end")
        self.body_text.insert("1.0", art.content_md)
        src = "DeepSeek" if art.source == "deepseek" else "本地模板（未配 DeepSeek Key）"
        self.log(f"已生成《{art.title}》，来源：{src}，选题：{art.topic}")

    def on_check(self):
        self.log("正在测试微信连接（只取 access_token，不发文）…")
        suffix = self.collect_config().credential_suffix

        def work():
            try:
                WeChatClient(env_suffix=suffix).access_token()
                self.after(0, lambda: self.log("微信连接正常，IP 白名单和密钥都没问题。"))
            except Exception as e:  # noqa: BLE001
                self.after(0, lambda: self.log(f"连接失败：{e}"))
        self._busy(work)

    def on_run(self, mode):
        cfg = self.collect_config()
        cfg.publish_mode = mode
        problems = cfg.validate()
        if problems:
            messagebox.showwarning("还差一点", "；".join(problems))
            return
        if mode == "publish" and not messagebox.askyesno(
                "确认发布", "将生成推文并直接发布到公众号，粉丝会收到。确定吗？"):
            return
        self.store.upsert(cfg)
        self.store.save()
        self.log("正在执行：" + PUBLISH_MODES[mode] + "…")

        def work():
            try:
                result = run_once(cfg, force=True,
                                  history_path=self.store.history_path(),
                                  output_dir=self.store.output_dir())
                self.after(0, lambda: self.log(f"完成：{result}"))
            except Exception as e:  # noqa: BLE001
                self.after(0, lambda: self.log(f"失败：{e}"))
        self._busy(work)


if __name__ == "__main__":
    App().mainloop()
