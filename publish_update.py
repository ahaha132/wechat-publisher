# -*- coding: utf-8 -*-
"""发布新版时用：给安装包（和可选 zip）算 SHA256 + 大小，生成 version.json。

用法：
  python publish_update.py <setup.exe> <version> <setup_url> [notes] [zip] [zip_url]

例：
  python publish_update.py WeChatPublisher-v0.4.6-Setup.exe 0.4.6 \
      https://github.com/ahaha132/wechat-publisher/releases/download/v0.4.6/WeChatPublisher-v0.4.6-Setup.exe \
      "v0.4.6 更新说明" WeChatPublisher-v0.4.6.zip \
      https://github.com/ahaha132/wechat-publisher/releases/download/v0.4.6/WeChatPublisher-v0.4.6.zip

生成的 version.json 里 download_url 直接指向安装包，sha256/size 也是
安装包的；同时写 setup_url/setup_sha256/setup_size，兼容旧版客户端
（旧版优先读 setup_url 走静默安装）。传了 zip 再加 zip_url/zip_sha256/zip_size
（zip 只是给手动下载用，自动更新不走 zip 覆盖）。

然后把安装包、zip 和 version.json 一起上传到托管处（GitHub Release 等），
用户软件里填的更新地址指向 version.json 即可。
"""
import hashlib
import json
import sys
from pathlib import Path


def _sha256_and_size(path: Path) -> tuple[str, int]:
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data)


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    setup_pkg, version, setup_url = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    notes = sys.argv[4] if len(sys.argv) > 4 else ""
    if not setup_pkg.exists():
        print(f"找不到安装包：{setup_pkg}")
        sys.exit(1)
    if not setup_url.lower().split("?", 1)[0].endswith(".exe"):
        print(f"setup_url 必须指向 .exe 安装包：{setup_url}")
        sys.exit(1)
    setup_sha256, setup_size = _sha256_and_size(setup_pkg)
    data = {
        "version": version,
        "download_url": setup_url,
        "sha256": setup_sha256,
        "size": setup_size,
        "setup_url": setup_url,
        "setup_sha256": setup_sha256,
        "setup_size": setup_size,
        "notes": notes,
    }
    if len(sys.argv) > 5:  # 可选 zip（手动下载用）+ zip URL
        if len(sys.argv) < 7:
            print("传了 zip 路径就必须同时传 zip_url")
            print(__doc__)
            sys.exit(1)
        zip_pkg, zip_url = Path(sys.argv[5]), sys.argv[6]
        if not zip_pkg.exists():
            print(f"找不到 zip：{zip_pkg}")
            sys.exit(1)
        zip_sha256, zip_size = _sha256_and_size(zip_pkg)
        data["zip_url"] = zip_url
        data["zip_sha256"] = zip_sha256
        data["zip_size"] = zip_size
    out = Path("version.json")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已生成 {out}：\n{json.dumps(data, ensure_ascii=False, indent=2)}")
    print("把安装包（和 zip）和 version.json 上传到同一托管处，"
          "用户下次启动就会收到更新提示，确认后静默安装并自动重启。")


if __name__ == "__main__":
    main()
