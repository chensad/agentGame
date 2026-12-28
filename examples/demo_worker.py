"""Deterministic worker for the offline demo. No model or network required."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ASSETS = Path(__file__).resolve().with_name("demo_assets")
SOURCES = {"game.js": "logic", "index.html": "scene", "scene.js": "scene"}
BRIEF = """# 星湾拾光

45 秒内左右移动飞船。每拾取一颗金星加 1 分，撞上陨石扣 1 点护盾，
受击后有 1 秒保护。初始 3 点护盾，耗尽或时间归零结束。
按空格或点按钮开始和重开。方向键、A/D 或触屏拖动控制移动。
"""

CHECKS = """
const assert = require('node:assert/strict');
const { start, step, width, shipY } = StarBay;
const g = start();
assert.equal(g.lives, 3);
assert.equal(g.time, 45);
step(g, .01, -1, () => .5);
assert.ok(g.x > 0 && g.items.length === 1);
step(g, .01, width + 1);
assert.ok(g.x < width);
function hit(rock) {
  g.items = [{ x: g.x, y: shipY, speed: 10, rock }];
  step(g, .01, g.x);
}
hit(false);
assert.equal(g.score, 1);
hit(true);
hit(true);
assert.equal(g.lives, 2);
g.lives = 1;
g.cooldown = 0;
hit(true);
assert.equal(g.over, true);
hit(false);
assert.equal(g.score, 1);
const fresh = start();
assert.ok(fresh.lives === 3 && fresh.score === 0 && !fresh.over);
fresh.time = .01;
step(fresh, .02, fresh.x, () => .5);
assert.ok(fresh.over && fresh.time === 0);
"""


def write(path, text):
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


def done(summary):
    return {"status": "done", "summary": summary}


def rework(target, summary):
    return {"status": "rework", "target": target, "summary": summary}


def qa(record=True):
    for name, owner in SOURCES.items():
        if not Path(name).is_file() or Path(name).read_bytes() != (ASSETS / name).read_bytes():
            return rework(owner, f"{name} 缺失或内容与样例不一致")
    node = shutil.which("node")
    summary = "三个游戏文件与样例逐字节一致。"
    if node:
        for name, args, suffix in [("game.js", [], CHECKS), ("scene.js", ["--check"], "")]:
            proc = subprocess.run([node, *args], input=(ASSETS / name).read_bytes() + suffix.encode(),
                                  capture_output=True, timeout=10)
            if proc.returncode:
                return rework(SOURCES[name], proc.stderr.decode(errors="replace")[:800])
        summary += "Node.js 已验证场景脚本语法及移动边界、生成、得分、受击保护、结束与重开逻辑。"
    else:
        summary += "未找到 Node.js，跳过 JavaScript 测试。"
    if record:
        write("reports/qa.md", f"# 自动测试\n\n{summary}\n\n本步骤未执行浏览器实机测试。\n")
    return done(summary)


def review():
    html = Path("index.html").read_text(encoding="utf-8")
    if re.findall(r'<script src="([^"]+)"', html) != ["game.js", "scene.js"]:
        return rework("scene", "脚本引用或顺序有误")
    if not all(tag in html for tag in ["<canvas", "<button", 'id="score"', 'id="health"']):
        return rework("scene", "缺少画布、开始按钮或状态栏")
    for name, owner in SOURCES.items():
        source = Path(name).read_text(encoding="utf-8")
        if re.search(r"https?://|\bfetch\(", source):
            return rework(owner, f"请移除 {name} 中的网络引用")
    summary = "脚本加载顺序、画布、开始按钮与状态栏标记正确。未发现 HTTP 地址或 fetch 调用。"
    write("reports/review.md", f"# 静态审查\n\n{summary}\n")
    return done(summary)


def run(task):
    if task == "brief":
        write("docs/brief.md", BRIEF)
        return done("已定义 45 秒拾星玩法、护盾和双端操作。")
    if task in {"logic", "scene"}:
        for name, owner in SOURCES.items():
            if task == owner:
                shutil.copyfile(ASSETS / name, name)
        return done("已生成移动、计分和碰撞逻辑。" if task == "logic" else "已生成离线画布、像素飞船和输入控制。")
    if task == "qa":
        return qa()
    if task == "review":
        return review()
    if task == "delivery":
        for stage in ("qa", "review"):
            report = Path(f"reports/{stage}.md")
            if not report.is_file() or not report.read_text(encoding="utf-8").strip():
                return rework(stage, f"缺少 {report}")
        write("README.md", BRIEF + """
在浏览器中直接打开 [index.html](index.html)。保留同目录中的 game.js 和 scene.js。
本游戏来自确定性离线演示。详见[自动测试](reports/qa.md)和[静态审查](reports/review.md)。
请在目标浏览器中另行验证触控、键盘和画面表现。
""")
        return done("已确认测试和静态审查报告，打开 index.html 即可游玩。")
    raise ValueError(f"未知演示任务 {task}")


def deliver(packet):
    """Demonstrate the same evidence and communication contract as a real worker."""
    task = packet["task"]
    name = task["id"]
    result = run(name)
    if packet["version"] == 1 or result["status"] != "done":
        return result
    for path in task["deliverables"]:
        if not Path(path).is_file() or not Path(path).stat().st_size:
            raise ValueError(f"文件未生成 {path}")
    if name == "brief":
        if Path("docs/brief.md").read_text(encoding="utf8") != BRIEF:
            raise ValueError("玩法说明与演示约定不一致")
        proof = "已逐字核对 docs/brief.md 的规则、计分、输入与结束条件"
        result["messages"] = [dict(to="scene", kind="info", text="触屏拖动与键盘都要支持，见 docs/brief.md。")]
        result["lessons"] = ["单局 45 秒，起始 3 点护盾，受击后 1 秒保护。"]
    elif name in ("logic", "scene"):
        files = [file for file, owner in SOURCES.items() if name == owner]
        if not all(Path(file).read_bytes() == (ASSETS / file).read_bytes() for file in files):
            raise ValueError("交付文件与样例不一致")
        proof = f"{'、'.join(files)} 已与离线样例逐字节核对，行为回归由 QA 执行"
        if name == "logic":
            result["messages"] = [dict(to="scene", kind="info", text="场景加载顺序为 game.js、scene.js。")]
            result["lessons"] = ["碰撞用例需区分首次受击和保护期内重复受击。"]
        else:
            result["issues"] = ["未进行移动设备真机操作"]
            result["lessons"] = ["在上层界面显示剩余时间和护盾，避免遮挡飞船。"]
    elif name in ("qa", "review"):
        proof = result["summary"]
        result["verdict"] = "APPROVED"
        if name == "qa":
            result["issues"] = ["本阶段未执行浏览器实机操作"]
            result["suggestions"] = ["补充真机横竖屏切换时的触控回归。"]
            result["lessons"] = ["固定输入与时步可复现碰撞并验证重开后的初始状态。"]
        else:
            result["lessons"] = ["离线资源审查要同时核对脚本加载顺序和外部资源依赖。"]
    else:
        proof = "确认两份独立报告均存在且非空，并核对 README.md 已生成"
        result["next_steps"] = ["在目标浏览器打开 index.html 验证操作与重开。"]
        result["lessons"] = ["交付时保留两个本地脚本与 HTML 的相对位置。"]
    result["verification"] = [proof]
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--verify"]:
        result = qa(record=False)
        print(result["summary"])
        sys.exit(0 if result["status"] == "done" else 1)
    try:
        result = deliver(json.load(sys.stdin))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result = {"status": "failed", "summary": str(error)}
    print(json.dumps(result))
