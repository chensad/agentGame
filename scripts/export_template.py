"""Build a fresh project template. Runtime files and games are never traversed."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]

PATTERNS = (
    "agent", "AGENTS.md", "README.md", "requirements.txt", ".gitignore",
    ".github/workflows/verify.yml",
    ".agent/config.yaml", ".agent/team.yaml", ".agent/constitution.md", ".agent/roles/*.md",
    ".agent/workflows/*.yaml", ".agent/adapters/*.md", ".agent/protocols/*.md",
    ".agent/schemas/*.json", ".agent/templates/*.md",
    "agentgame/*.py", "agentgame/web/*.css", "agentgame/web/*.js", "agentgame/web/*.html",
    "agentgame/web/han.woff2", "agentgame/web/FONT-LICENSE.txt",
    "examples/demo_worker.py", "examples/demo_assets/*.js", "examples/demo_assets/*.html",
    "tests/test_*.py", "scripts/export_template.py", "docs/dashboard.png", "docs/team.png",
    "docs/*.md", "docs/decisions/*.md",
)


def export():
    files = set()
    for pattern in PATTERNS:
        matches = list(ROOT.glob(pattern))
        if not matches:
            raise ValueError(f"模板文件缺失 {pattern}")
        for path in matches:
            if path != path.resolve() or not path.is_file():
                raise ValueError(f"不能打包链接或目录 {path}")
            files.add(path)
    archive = ROOT / "dist/agentgame-template.zip"
    archive.parent.mkdir(exist_ok=True)
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
        for file in sorted(files):
            bundle.write(file, "agentGame/" + file.relative_to(ROOT).as_posix())
    print(f"{archive}  ({len(files)} 个文件)")


if __name__ == "__main__":
    export()
