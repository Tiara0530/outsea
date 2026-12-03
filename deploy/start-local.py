"""Run the full procurement demo on this PC. No cloud account is required."""

import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen
import webbrowser


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
BASE = "http://127.0.0.1:8000"


def run():
    python = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(BACKEND / ".venv")], check=True)
    subprocess.run([python, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"],
                   cwd=BACKEND, check=True)
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        sys.exit("请先安装 Node.js 和 npm。")
    if not (FRONTEND / "node_modules/.bin" / ("vite.cmd" if os.name == "nt" else "vite")).exists():
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=FRONTEND, check=True)
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)
    with subprocess.Popen([python, "main.py", "--host", "127.0.0.1", "--port", "8000"], cwd=BACKEND) as server:
        try:
            for _ in range(100):
                if server.poll() is not None:
                    sys.exit("后端未能启动，请查看窗口里的错误信息。")
                try:
                    with urlopen(BASE + "/api/v1/health", timeout=1) as response:
                        if json.load(response)["data"]["status"] == "up":
                            break
                except (URLError, TimeoutError):
                    time.sleep(0.3)
            else:
                sys.exit("等待本地服务启动超时。")
            webbrowser.open(BASE + "/demo/selection.html")
            print("本地采购页面已打开。关闭服务请按 Ctrl+C。", flush=True)
            if "--check-ai" in sys.argv:
                for quantity in (100, 20):
                    text = f"在德国销售贴牌迷你主机，先打样 2 台，首批 {quantity} 台。"
                    request = Request(BASE + "/api/v1/public/sourcing-assistant/search",
                                      json.dumps({"text": text}).encode(), {"Content-Type": "application/json"})
                    with urlopen(request, timeout=35) as response:
                        result = json.load(response)
                    data = result.get("data") or {}
                    brief = data.get("brief", {})
                    passed = (data.get("mode") == "deepseek" and brief.get("sampleQty") == 2
                              and brief.get("batchQty") == quantity and bool(data.get("candidates")))
                    print(f"首批 {quantity} 台 · 真实 AI 验证" + ("通过" if passed else "未通过"),
                          "· 返回模式", data.get("mode", result.get("code")), flush=True)
            server.wait()
        except KeyboardInterrupt:
            pass
        finally:
            if server.poll() is None:
                server.terminate()


if __name__ == "__main__":
    run()
