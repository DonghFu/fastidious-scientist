#!/usr/bin/env python3
"""Maintain the experiment registry, approvals and task logs."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import quote

DATA_PREFIX = "window.EXPERIMENT_DATA = "
LOG_START = "<!-- experimentctl:start -->"
LOG_END = "<!-- experimentctl:end -->"
STATES = {"running", "completed", "failed", "interrupted", "stopped"}
PRIVATE = re.compile(r"(?:api[_-]?key|password|secret|access[_-]?token|authorization|credential)", re.I)
REFERENCE = re.compile(r"(?:[_-](?:file|path|env|ref))$", re.I)
LITERAL_SECRET = re.compile(r"(?:\b(?:sk-|gh[pousr]_|github_pat_|hf_)[\w.-]{18,}|\bBearer [\w.-]{16,})", re.I)


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        file.write(content)
    try:
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o777)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def encode(data, **kwargs):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, **kwargs)


def redact(value):
    if isinstance(value, dict):
        return {key: "[已隐藏]" if PRIVATE.search(key) and not REFERENCE.search(key) else redact(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return LITERAL_SECRET.sub("[已隐藏]", value) if isinstance(value, str) else value


def read_data(path):
    raw = path.read_text(encoding="utf-8").strip()
    if not raw.startswith(DATA_PREFIX) or not raw.endswith(";"):
        raise ValueError("看板数据需使用 window.EXPERIMENT_DATA = JSON; 格式。")
    data = json.loads(raw[len(DATA_PREFIX):-1])
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        raise ValueError("看板数据缺少 runs 数组。")
    if any(not isinstance(run, dict) or not isinstance(run.get("id"), str) for run in data["runs"]):
        raise ValueError("看板实验记录需包含字符串 ID。")
    return data


def write_data(path, data):
    # Keep each run on one line for existing PROPS dashboard update scripts.
    metadata = {key: value for key, value in data.items() if key != "runs"}
    header = encode(metadata, separators=(",", ":"))[:-1]
    rows = [encode({"id": run["id"], **run}, separators=(",", ":")) for run in data["runs"]]
    content = header + ("," if metadata else "") + '\n  "runs": [\n'
    content += ",\n".join("    " + row for row in rows) + "\n  ]\n};\n"
    write(path, DATA_PREFIX + content)


def dashboard(root):
    base = root / "experiment-dashboard"
    alternate = base / "agent-workspace"
    return alternate if (alternate / "data.js").is_file() else base


@contextmanager
def locked(path):
    with path.open("a+b") as file:
        if os.name == "nt":
            import msvcrt

            if file.tell() == 0:
                file.write(b"\0")
                file.flush()
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX)
        yield


def require(section, fields):
    if not isinstance(section, dict):
        raise ValueError("配置分组应为 JSON 对象。")
    missing = [key for key in fields if not section.get(key)]
    if missing:
        raise ValueError(f"必填字段待填写 {'、'.join(missing)}。")


def validate_plan(plan):
    require(plan, ("name", "objective", "pipeline", "code", "model", "datasets",
                   "benchmark", "hyperparameters", "run"))
    if not isinstance(plan["pipeline"], list) or not all(isinstance(step, str) and step.strip()
                                                          for step in plan["pipeline"]):
        raise ValueError("pipeline 应为非空步骤列表。")
    require(plan["code"], ("source", "revision"))
    require(plan["model"], ("name", "revision", "location"))
    if not isinstance(plan["datasets"], list):
        raise ValueError("datasets 应为列表。")
    for dataset in plan["datasets"]:
        require(dataset, ("name", "split", "revision", "location"))
    require(plan["benchmark"], ("name", "split", "protocol", "metrics"))
    require(plan["run"], ("location", "cwd", "command", "output", "resources", "log_sources"))
    if not isinstance(plan["run"]["log_sources"], list) or not isinstance(plan["hyperparameters"], dict):
        raise ValueError("log_sources 应为列表，hyperparameters 应为 JSON 对象。")
    if not isinstance(plan.get("config_files", []), list):
        raise ValueError("config_files 应为路径列表。")
    applied = [plan["name"], plan["objective"], plan["run"]["command"], plan["run"]["cwd"]]
    if not all(isinstance(value, str) and value.strip() for value in applied):
        raise ValueError("实验名称、目标、启动命令和工作目录应为非空文本。")
    if redact(plan) != plan:
        raise ValueError("方案含凭据字段或疑似凭据。只记录外部引用。")


def config_hashes(root, plan):
    hashes = {}
    for name in plan.get("config_files", []):
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"config_files 仅填写工作区内文件。{name}")
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def revision_for(plan, hashes):
    return hashlib.sha256(encode([plan, hashes], sort_keys=True).encode()).hexdigest()


def managed_log(root, run):
    path = root / "experiments" / run["id"] / "task.md"
    plan, flow = run.get("plan"), run.get("workflow")
    check = run.get("lastCheck", {})
    fence = chr(96) * 3
    sections = [LOG_START]
    if plan and flow:
        version = flow["revision"]
        config = {key: value for key, value in plan.items() if key not in {"name", "objective", "pipeline"}}
        sections += ["## 实验目标", plan["objective"], "## 流水线",
                     "\n".join(f"{index}. {step}" for index, step in enumerate(plan["pipeline"], 1)),
                     "## 实验配置", f"{fence}json\n{encode(config, indent=2)}\n{fence}",
                     "## 启动确认", f"- 状态 {flow['state']}\n- [方案 {version[:12]}](plans/{version}.json)"]
        if flow.get("approval"):
            approval = flow["approval"]
            sections.append(f"- {approval['at']} · {approval['reply']} {approval.get('reference', '')}".rstrip())
    sections += ["## 进展与结果"]
    if run.get("recordFocus"):
        sections += ["### 本项目记录重点", run["recordFocus"]]
    if check:
        sections.append(f"- 核验 {check['at']} · {check['access']}\n"
                        + "\n".join(f"- 证据 {source}" for source in check["sources"]))
        if check.get("note"):
            sections.append(check["note"])
    else:
        sections.append("等待首次核验。")
    if run.get("progressNote"):
        sections.append(run["progressNote"])
    if run.get("results"):
        sections.append("\n".join(f"- {key} · {value}" for key, value in run["results"].items()))
    if run.get("effectiveConfig"):
        sections += ["## 实际生效配置", f"{fence}json\n{encode(run['effectiveConfig'], indent=2)}\n{fence}"]
    if run.get("steps"):
        latest = run["steps"][-1]
        sections.append(f"{fence}json\n{encode(latest, indent=2)}\n{fence}")
    if flow:
        sections += ["## 实验事件",
                     "\n".join(f"- {event['at']} · {event['text']}" for event in flow["events"])]
    sections.append(LOG_END)
    block = "\n\n".join(sections)
    old = path.read_text(encoding="utf-8") if path.is_file() else f"# {run.get('name') or run['id']}\n"
    if LOG_START in old and LOG_END in old:
        prefix, rest = old.split(LOG_START, 1)
        _, suffix = rest.split(LOG_END, 1)
        text = prefix + block + suffix
    else:
        text = old.rstrip() + "\n\n" + block + "\n"
    write(path, text)


def build_index(root):
    groups = {"根目录": {"file-index.md"}}
    errors = []
    for directory, folders, files in os.walk(root, onerror=lambda error: errors.append(str(error))):
        here = Path(directory)
        folders[:] = sorted(folder for folder in folders if folder != ".git")
        links = [folder for folder in folders if (here / folder).is_symlink()]
        for name in sorted(files + links):
            if name == ".git":
                continue
            path = (here / name).relative_to(root)
            group = path.parts[0] if len(path.parts) > 1 else "根目录"
            groups.setdefault(group, set()).add(path.as_posix())
    count = sum(map(len, groups.values()))
    lines = ["# 工作区文件索引", "", f"共 {count} 条路径，涵盖 Git 忽略文件。",
             "符号链接以入口列示，Git 内部目录跳过。"]
    for group in sorted(groups, key=lambda value: (value != "根目录", value)):
        lines += ["", f"## {group}", ""]
        for path in sorted(groups[group]):
            label = path.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]").replace("\n", "⏎")
            lines.append(f"- [{label}](./{quote(path, safe='/')})")
    if errors:
        lines += ["", "## 无法访问的目录", "", *[f"- {error}" for error in errors]]
    output = root / "file-index.md"
    write(output, "\n".join(lines) + "\n")
    return {"index": str(output), "paths": count, "errors": errors}


def add_event(run, text, at=None):
    run["workflow"]["events"].append({"at": at or now(), "text": text})


def register(root, data, run, args):
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    validate_plan(plan)
    hashes = config_hashes(root, plan)
    revision = revision_for(plan, hashes)
    flow = run.get("workflow", {})
    if flow.get("revision") == revision:
        return {"id": args.id, "revision": revision, "state": flow["state"]}
    if flow.get("state") in {"launching", "running"} or run.get("status") == "running":
        raise ValueError("先核实在跑进程。另一个并行方案使用新的实验 ID。")
    context_path = root / "tools" / "research-context.json"
    if context_path.is_file():
        context = json.loads(context_path.read_text(encoding="utf-8"))
        run["recordFocus"] = redact(context.get("notes", {}).get("task", ""))
    run.update(
        id=args.id, name=plan["name"], method=plan.get("method", ""), model=plan["model"]["name"],
        node=plan["run"]["location"], dataset=", ".join(item["name"] for item in plan["datasets"]),
        folder=plan["run"]["output"], status="preparing", plan=plan, snapshotAt=now(),
        config={key: value if isinstance(value, (str, int, float, bool)) else encode(value)
                for key, value in plan["hyperparameters"].items()}, configText=encode(plan, indent=2),
        workflow={"revision": revision, "config_hashes": hashes, "state": "pending_confirmation",
                  "events": flow.get("events", [])},
    )
    if "total" in plan:
        run["total"] = plan["total"]
    if "panel" in plan["benchmark"]:
        run["panel"] = plan["benchmark"]["panel"]
    path = root / "experiments" / args.id / "plans" / f"{revision}.json"
    write(path, encode({"plan": plan, "config_hashes": hashes}, indent=2) + "\n")
    add_event(run, f"登记方案 {revision[:12]}，等待确认。")
    if not any(item.get("id") == args.id for item in data["runs"]):
        data["runs"].insert(0, run)
    return {"id": args.id, "revision": revision, "state": "pending_confirmation"}


def observe(run, snapshot):
    snapshot = redact(snapshot)
    require(snapshot, ("observed_at", "access", "sources"))
    stamp = datetime.fromisoformat(snapshot["observed_at"])
    if stamp.utcoffset() is None:
        raise ValueError("observed_at 需包含时区。")
    previous = run.get("lastCheck", {}).get("at")
    if previous and stamp < datetime.fromisoformat(previous):
        raise ValueError("这条记录早于最近一次核验。")
    access = snapshot["access"]
    if access not in {"verified", "unavailable"}:
        raise ValueError("access 使用 verified 或 unavailable。")
    if not isinstance(snapshot["sources"], list) or not all(isinstance(item, str) for item in snapshot["sources"]):
        raise ValueError("sources 应为证据位置列表。")
    run["lastCheck"] = {"at": snapshot["observed_at"], "access": access,
                        "sources": snapshot["sources"], "note": snapshot.get("note", "")}
    if access == "unavailable":
        return
    status = snapshot.get("status")
    flow = run.get("workflow")
    previous_state = flow["state"] if flow else run.get("status")
    if status:
        if status not in STATES:
            raise ValueError(f"未知运行状态 {status}。")
        run["status"] = "interrupted" if status == "failed" else status
        if flow:
            flow["state"] = status
        if status == "running" and not run.get("startedAt"):
            run["startedAt"] = snapshot.get("started_at", snapshot["observed_at"])
    for source, target in (("progress", "progress"), ("summary", "progressNote"),
                           ("checkpoint", "checkpointLatest"), ("evaluations", "evaluations"),
                           ("effective_config", "effectiveConfig"), ("artifacts", "artifacts")):
        if source in snapshot:
            run[target] = snapshot[source]
    if "metrics" in snapshot:
        run["results"] = {**run.get("results", {}), **snapshot["metrics"]}
    if "steps" in snapshot:
        points = {row["step"]: row for row in run.get("steps", []) if "step" in row}
        for point in snapshot["steps"]:
            step = point["step"]
            if type(step) is not int or step < 0:
                raise ValueError("指标步数需为非负整数。")
            points[step] = {**points.get(step, {}), **point}
        run["steps"] = [row for _, row in sorted(points.items())]
    if flow and status and status != previous_state:
        add_event(run, f"据 {snapshot['sources'][0]} 核实状态为 {status}。", snapshot["observed_at"])
    run["snapshotAt"] = snapshot["observed_at"]


def mutate(root, data, run, args):
    if args.action == "register":
        return register(root, data, run, args)
    if not run:
        raise ValueError(f"未登记实验 {args.id}。")
    if args.action == "observe":
        observe(run, json.loads(args.snapshot.read_text(encoding="utf-8")))
        return {"id": args.id, "status": run.get("status"), "lastCheck": run["lastCheck"]}
    if "workflow" not in run:
        raise ValueError("已有记录需先登记启动方案。")
    flow = run["workflow"]
    actual = revision_for(run["plan"], config_hashes(root, run["plan"]))
    if actual != flow["revision"] or args.revision not in {actual, actual[:12]}:
        raise ValueError("方案版本或配置哈希已变化。重新登记并请求确认。")
    if args.action == "approve":
        if flow["state"] not in {"pending_confirmation", "approved", "failed", "interrupted", "stopped"}:
            raise ValueError(f"当前方案状态为 {flow['state']}。")
        if not args.reply.strip():
            raise ValueError("记录用户确认原话。")
        flow["approval"] = {"at": now(), "reply": redact(args.reply.strip()),
                            "reference": redact(args.reference), "revision": actual}
        flow["state"] = "approved"
        add_event(run, f"用户确认方案 {actual[:12]}。")
        return {"id": args.id, "revision": actual, "state": "approved"}
    if flow["state"] != "approved" or flow.get("approval", {}).get("revision") != actual:
        raise ValueError("这次启动需要当前方案的用户确认。")
    flow["state"] = "launching"
    add_event(run, f"已领取方案 {actual[:12]} 的单次启动许可。")
    launch = run["plan"]["run"]
    return {"id": args.id, "revision": actual, "location": launch["location"],
            "cwd": launch["cwd"], "command": launch["command"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("index")
    commands.add_parser("summary")
    for action in ("register", "approve", "claim-launch", "observe"):
        command = commands.add_parser(action)
        command.add_argument("id")
        if action == "register":
            command.add_argument("--plan", type=Path, required=True)
        if action in {"approve", "claim-launch"}:
            command.add_argument("--revision", required=True)
        if action == "approve":
            command.add_argument("--reply", required=True)
            command.add_argument("--reference", default="")
        if action == "observe":
            command.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.action == "index":
            print(encode(build_index(root)))
            return
        data_file = dashboard(root) / "data.js"
        if args.action == "summary":
            for run in read_data(data_file)["runs"]:
                print(encode({key: run.get(key) for key in
                              ("id", "name", "status", "workflow", "results", "lastCheck")}))
            return
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}", args.id):
            raise ValueError("实验 ID 使用字母、数字、连字符或下划线。")
        with locked(data_file.with_name(".registry.lock")):
            data = read_data(data_file)
            run = next((entry for entry in data["runs"] if entry.get("id") == args.id), {})
            result = mutate(root, data, run, args)
            data["syncedAt"] = now()
            write_data(data_file, data)
            managed_log(root, run)
            print(encode(result))
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
