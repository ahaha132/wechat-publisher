# -*- coding: utf-8 -*-
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
import publisher as pub  # noqa: E402


def cfg(**kw):
    base = dict(account_name="示例号", theme="模具编程", topics=["选题A", "选题B", "选题C"])
    base.update(kw)
    return pub.Config(**base)


class TestCore(unittest.TestCase):
    def test_validate_requires_theme(self):
        self.assertTrue(pub.Config().validate())
        self.assertEqual(cfg().validate(), [])

    def test_personal_account_cannot_auto_publish(self):
        problems = cfg(publish_mode="publish").validate()
        self.assertTrue(any("草稿箱" in x for x in problems))
        self.assertEqual(cfg(publish_mode="publish", account_type="certified").validate(), [])

    def test_pick_topic_avoids_recent(self):
        day = dt.date(2026, 12, 12)
        first = pub.pick_topic(cfg(), day, [])
        history = [{"topic": first}]
        self.assertNotEqual(pub.pick_topic(cfg(), day, history), first)

    def test_parse_article_json_with_fence(self):
        text = '```json\n{"title":"标题","digest":"摘要","content_md":"' + "正文" * 120 + '"}\n```'
        art = pub.parse_article_json(text, "选题A")
        self.assertEqual(art.title, "标题")

    def test_markdown_html_escapes_and_styles(self):
        html = pub.markdown_to_wechat_html("## 小节\n- 一点 **重点**\n<script>x</script>", "示例号")
        self.assertIn("<h2", html)
        self.assertIn("<strong>重点</strong>", html)
        self.assertNotIn("<script>", html)
        self.assertIn("示例号", html)

    def test_local_template_when_no_key(self):
        import os
        old = os.environ.pop("DEEPSEEK_API_KEY", None)
        try:
            art = pub.generate_article(cfg(), dt.date(2026, 12, 12), [])
        finally:
            if old:
                os.environ["DEEPSEEK_API_KEY"] = old
        self.assertEqual(art.source, "local-template")
        self.assertIn("本地模板", art.content_md)

    def test_cover_generated(self):
        art = pub.Article(title="UG 拆电极：火花位留多少才不废模", digest="d", content_md="x")
        with tempfile.TemporaryDirectory() as d:
            out = pub.make_cover(art, "示例号", Path(d) / "cover.jpg")
            self.assertTrue(out.exists() and out.stat().st_size > 1000)

    def test_wechat_error_hints(self):
        self.assertIn("白名单", str(pub.WeChatError(40164, "invalid ip")))
        self.assertIn("草稿箱", str(pub.WeChatError(48001, "api unauthorized")))

    def test_run_once_preview_and_dedupe(self):
        import os
        old_key = os.environ.pop("DEEPSEEK_API_KEY", None)
        with tempfile.TemporaryDirectory() as d:
            old_hist, old_out = pub.HISTORY_PATH, pub.OUTPUT_DIR
            pub.HISTORY_PATH, pub.OUTPUT_DIR = Path(d) / "h.json", Path(d) / "out"
            try:
                r1 = pub.run_once(cfg(publish_mode="draft"), dt.date(2026, 12, 12),
                                  client=FakeClient())
                self.assertEqual(r1["status"], "draft")
                r2 = pub.run_once(cfg(publish_mode="draft"), dt.date(2026, 12, 12),
                                  client=FakeClient())
                self.assertEqual(r2["status"], "skipped")
            finally:
                pub.HISTORY_PATH, pub.OUTPUT_DIR = old_hist, old_out
                if old_key:
                    os.environ["DEEPSEEK_API_KEY"] = old_key


class TestAccountStore(unittest.TestCase):
    def test_switch_isolates_theme_and_history(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "accounts.json"
            store = pub.AccountStore()
            store.upsert(cfg(account_name="免费好用软件", theme="免费软件推荐",
                             publish_time="20:00"))
            store.upsert(cfg(account_name="模具编程小助手", theme="UG拆电极",
                             publish_time="21:00", credential_suffix="2"))
            store.save(path)
            loaded = pub.AccountStore.load(path)
            self.assertEqual(loaded.active, "模具编程小助手")
            a = loaded.switch("免费好用软件")
            self.assertEqual((a.theme, a.publish_time), ("免费软件推荐", "20:00"))
            self.assertNotEqual(loaded.history_path("免费好用软件"),
                                loaded.history_path("模具编程小助手"))
            loaded.remove("模具编程小助手")
            self.assertEqual(list(loaded.accounts), ["免费好用软件"])


class TestSettingsAndKeys(unittest.TestCase):
    def test_app_settings_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "app_settings.json"
            pub.save_app_settings({"ui_theme": "dark", "font_size": 12,
                                   "language": "en", "bogus": 1}, path)
            loaded = pub.load_app_settings(path)
            self.assertEqual(loaded, {"ui_theme": "dark", "font_size": 12,
                                      "language": "en",
                                      "update_url": pub.APP_SETTING_DEFAULTS["update_url"]})

    def test_keys_saved_and_read(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "keys.local.json"
            old = os.environ.pop("WECHAT_APPID_2", None)
            try:
                pub.save_keys({"WECHAT_APPID_2": " wx-test "}, path)
                self.assertEqual(pub.load_keys(path)["WECHAT_APPID_2"], "wx-test")
                self.assertEqual(os.environ["WECHAT_APPID_2"], "wx-test")
            finally:
                os.environ.pop("WECHAT_APPID_2", None)
                if old:
                    os.environ["WECHAT_APPID_2"] = old


class TestAutoUpdate(unittest.TestCase):
    def test_version_compare(self):
        self.assertTrue(pub.is_newer("0.4.0", "0.3.3"))
        self.assertTrue(pub.is_newer("v1.0", "0.9.9"))
        self.assertFalse(pub.is_newer("0.3.3", "0.3.3"))
        self.assertFalse(pub.is_newer("0.3.2", "0.3.3"))

    def test_check_update_local_file(self):
        import json as _json
        with tempfile.TemporaryDirectory() as d:
            vf = Path(d) / "version.json"
            vf.write_text(_json.dumps({"version": "9.9.9",
                                       "download_url": "https://example.com/x.zip"}),
                          encoding="utf-8")
            info = pub.check_update(vf.as_uri())
            self.assertEqual(info["version"], "9.9.9")
            vf.write_text(_json.dumps({"version": "0.0.1",
                                       "download_url": "https://example.com/x.zip"}),
                          encoding="utf-8")
            self.assertIsNone(pub.check_update(vf.as_uri()))


class FakeClient:
    def upload_thumb(self, path):
        assert Path(path).exists()
        return "thumb-1"

    def add_draft(self, config, article, thumb_id):
        assert thumb_id == "thumb-1" and article.title
        return "draft-1"

    def publish_draft(self, draft_id):
        return "pub-1"


if __name__ == "__main__":
    unittest.main()
