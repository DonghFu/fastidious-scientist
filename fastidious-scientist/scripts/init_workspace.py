#!/usr/bin/env python3
"""Install the handoff workflow and a local dashboard in an existing workspace."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
from urllib.parse import quote


ASSETS = Path(__file__).resolve().parents[1] / "assets"
BEGIN = "<!-- agent-experiment-workspace:start -->"
END = "<!-- agent-experiment-workspace:end -->"
NOTES_BEGIN = "<!-- fastidious-scientist:research-context:start -->"
NOTES_END = "<!-- fastidious-scientist:research-context:end -->"
PREVIOUS_TOOL_HASH = "0ef95bade8348d4c2205165a2e3e924d0293eeb68318e5b12ea487f70102b1b5"

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("experimentctl", ASSETS / "experimentctl.py")
ctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ctl)


def choose_dashboard(root):
    base = ctl.dashboard(root)
    if not base.exists() or not any(base.iterdir()):
        return base, False
    if (base / "index.html").is_file():
        try:
            ctl.read_data(base / "data.js")
        except (ValueError, OSError):
            pass
        else:
            return base, True
    alternate = root / "experiment-dashboard" / "agent-workspace"
    if alternate.exists() and any(alternate.iterdir()):
        raise ValueError(f"现有看板和备用目录均有文件。请先核对 {alternate}。")
    return alternate, False


def read_context(path, root):
    context = json.loads(path.read_text(encoding="utf-8"))
    ctl.require(context, ("research_direction", "direction_source", "notes"))
    if not isinstance(context["research_direction"], str) or not context["research_direction"].strip():
        raise ValueError("research_direction 需说明已确认的项目研究方向。")
    if context["direction_source"] not in ("user", "workspace"):
        raise ValueError("direction_source 使用 user 或 workspace。")
    evidence = context.get("evidence", [])
    if not isinstance(evidence, list) or (context["direction_source"] == "workspace" and not evidence):
        raise ValueError("从工作区确认方向时，填写支持判断的已阅读文件。")
    for item in evidence:
        ctl.require(item, ("path", "finding"))
        name = item["path"]
        if not isinstance(name, str) or Path(name).is_absolute():
            raise ValueError("证据路径需使用工作区相对路径。")
        source = (root / name).resolve()
        if not source.is_relative_to(root) or not source.is_file():
            raise ValueError(f"无法在工作区核实证据文件 {name}。")
        if not isinstance(item["finding"], str) or not item["finding"].strip():
            raise ValueError(f"填写该证据支持的事实。{name}")
    for name in ("agent", "handoff", "redline", "task"):
        value = context["notes"].get(name) if isinstance(context["notes"], dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"缺少结合研究方向填写的 {name} 注意事项。")
    if not isinstance(context.get("primary_metric", ""), str):
        raise ValueError("primary_metric 应为指标键名。")
    if ctl.redact(context) != context:
        raise ValueError("研究工作区说明仅记录凭据引用位置。")
    return context


def managed_text(current, body, start, end):
    block = f"{start}\n{body.strip()}\n{end}"
    if start in current and end in current:
        prefix, remainder = current.split(start, 1)
        _, suffix = remainder.split(end, 1)
        return prefix + block + suffix
    if start in current or end in current:
        raise ValueError(f"现有文档的管理区块标记不完整。{start}")
    return current.rstrip() + "\n\n" + block + "\n" if current.strip() else block + "\n"


def research_notes(context, manager_link):
    direction = context["research_direction"].strip()
    notes = context["notes"]
    evidence = "\n".join(
        f"- [{item['path']}]({quote(item['path'], safe='/')}) · {item['finding']}"
        for item in context.get("evidence", [])
    )
    navigation = f"## 研究方向与核对依据\n\n{direction}"
    if evidence:
        navigation += "\n\n" + evidence
    navigation += "\n\n" + notes["agent"].strip()
    return {
        "agent.md": navigation,
        "handoff.md": f"## 本项目的实验交接要点\n\n{notes['handoff'].strip()}\n\n"
                      f"实验登记和核验通过[实验工具]({manager_link})执行。",
        "redline.md": f"## 本项目启动前的专项核对\n\n{notes['redline'].strip()}",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Existing workspace root")
    parser.add_argument("--context", type=Path, required=True, help="Reviewed research context JSON")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    if not root.is_dir():
        parser.error("工作区必须是目录。")

    try:
        context = read_context(args.context, root)
        target, reused = choose_dashboard(root)
        tools = root / "tools"
        manager = tools / "experimentctl.py"
        signature = '"""Maintain the experiment registry, approvals and task logs."""'
        current_tool = (ASSETS / "experimentctl.py").read_bytes()
        if manager.exists():
            existing_tool = manager.read_bytes()
            compatible = existing_tool == current_tool or hashlib.sha256(existing_tool).hexdigest() == PREVIOUS_TOOL_HASH
        else:
            compatible = True
        if not compatible:
            manager = tools / "agent_experimentctl.py"
            if manager.exists() and signature not in manager.read_text(encoding="utf-8"):
                raise ValueError("现有实验工具路径有冲突。")
        variables = {"{{WORKSPACE}}": root.name,
                     "{{DASHBOARD}}": target.relative_to(root).as_posix(),
                     "{{RESEARCH_DIRECTION}}": context["research_direction"].strip(),
                     "{{CTL}}": manager.relative_to(root).as_posix()}
        written = []
        updated = []

        def render(source):
            content = source.read_text(encoding="utf-8")
            for marker, value in variables.items():
                content = content.replace(marker, value)
            return content

        def put(path, body):
            if not path.exists():
                written.append(path)
            elif path.read_text(encoding="utf-8") != body:
                updated.append(path)
            else:
                return
            ctl.write(path, body)

        if not manager.exists() or hashlib.sha256(manager.read_bytes()).hexdigest() == PREVIOUS_TOOL_HASH:
            listing = updated if manager.exists() else written
            manager.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ASSETS / "experimentctl.py", manager)
            listing.append(manager)
        context_path = tools / "research-context.json"
        put(context_path, ctl.encode(context, indent=2) + "\n")
        for name, notes in research_notes(context, variables["{{CTL}}"]).items():
            path = root / name
            current = path.read_text(encoding="utf-8") if path.exists() else render(ASSETS / name)
            put(path, managed_text(current, notes, NOTES_BEGIN, NOTES_END))
        example = tools / "experiment-plan.example.json"
        if not example.exists():
            put(example, render(ASSETS / example.name))
        instructions = root / "AGENTS.md"
        current = instructions.read_text(encoding="utf-8") if instructions.is_file() else "# 工作区约定\n"
        put(instructions, managed_text(current, render(ASSETS / "agents-section.md"), BEGIN, END))
        if not reused:
            for name in ("index.html", "styles.css", "app.js"):
                path = target / name
                ctl.write(path, (ASSETS / "dashboard" / name).read_text(encoding="utf-8"))
                written.append(path)
            data = {"projectName": root.name, "syncedAt": None, "runs": [],
                    "primaryMetric": context.get("primary_metric", "")}
            path = target / "data.js"
            ctl.write_data(path, data)
            written.append(path)
        (root / "experiments").mkdir(exist_ok=True)
        index = ctl.build_index(root)
        print(ctl.encode({"root": str(root), "dashboard": str(target / "index.html"),
                          "mode": "reuse" if reused else "created",
                          "tool": manager.relative_to(root).as_posix(),
                          "created": [path.relative_to(root).as_posix() for path in written],
                          "updated": [path.relative_to(root).as_posix() for path in updated],
                          **index}, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
