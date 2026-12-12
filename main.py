# -*- coding: utf-8 -*-
"""命令行入口（多账号）：
  无参数开面板 / --once 跑当前账号 / --once --all 跑全部账号
  --account 账号名 指定账号 / --daemon 常驻按各账号时间自动跑 / --check 测连接
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "engine"))
from publisher import AccountStore, WeChatClient, run_once  # noqa: E402


def run_account(store: AccountStore, name: str, force: bool = False) -> dict:
    cfg = store.accounts[name]
    result = run_once(cfg, force=force, history_path=store.history_path(name),
                      output_dir=store.output_dir(name))
    return {"account": name, **result}


def main():
    ap = argparse.ArgumentParser(description="微信公众号每日推文插件（多账号）")
    ap.add_argument("--once", action="store_true", help="立即跑一次")
    ap.add_argument("--all", action="store_true", help="配合 --once：跑全部账号")
    ap.add_argument("--account", default="", help="指定账号名称（默认当前账号）")
    ap.add_argument("--list-accounts", action="store_true", help="列出全部账号")
    ap.add_argument("--daemon", action="store_true",
                    help="常驻，每天到各账号自己的 publish_time 自动跑")
    ap.add_argument("--check", action="store_true", help="只测试微信连接（取 access_token）")
    ap.add_argument("--force", action="store_true", help="今天已跑过也再跑一次")
    args = ap.parse_args()
    store = AccountStore.load()

    if args.list_accounts:
        for name, cfg in store.accounts.items():
            mark = "*" if name == store.active else " "
            print(f"{mark} {name}｜主题：{cfg.theme or '未填写'}｜每天 {cfg.publish_time}｜{cfg.publish_mode}")
        return
    if args.check:
        name = args.account or store.active
        WeChatClient(env_suffix=store.accounts[name].credential_suffix).access_token()
        print(f"账号「{name}」微信连接正常：密钥和 IP 白名单都没问题。")
        return
    if args.once:
        names = list(store.accounts) if args.all else [args.account or store.active]
        for name in names:
            print(json.dumps(run_account(store, name, args.force), ensure_ascii=False, indent=2))
        return
    if args.daemon:
        print("定时模式启动（多账号），每天到各账号设定时间自动执行。Ctrl+C 停止。")
        while True:
            store = AccountStore.load()  # 每轮重读，面板里改了时间/主题立刻生效
            now = dt.datetime.now().strftime("%H:%M")
            for name, cfg in store.accounts.items():
                if now == cfg.publish_time:
                    try:
                        print(now, json.dumps(run_account(store, name), ensure_ascii=False))
                    except Exception as e:  # noqa: BLE001
                        print(now, f"账号「{name}」执行失败：", e)
            time.sleep(30)
    from gui import App
    App().mainloop()


if __name__ == "__main__":
    # exe 是无控制台窗口版：命令行模式出错时写日志并返回错误码，不弹框卡住
    if len(sys.argv) > 1:
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
        try:
            main()
        except Exception as e:  # noqa: BLE001
            msg = f"执行失败：{e}"
            try:
                (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
                 else Path(__file__).resolve().parent).joinpath("cli.log").write_text(
                     msg, encoding="utf-8")
            except Exception:
                pass
            print(msg)
            sys.exit(1)
    else:
        main()
