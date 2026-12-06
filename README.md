<p align="center">
  <img src="docs/images/logo.png" alt="The Fastidious Scientist 的烧瓶与勾选标志" width="112">
</p>
<h1 align="center">The Fastidious Scientist</h1>
<p align="center">一个让 Codex 等 Agent 接手、登记和复现实验的 Skill</p>
<p align="center">
  <strong><a href="https://donghfu.github.io/fastidious-scientist/">项目主页 ↗</a></strong>
  &nbsp; · &nbsp;
  <a href="#让你的-agent-安装并初始化">安装 Skill</a>
  &nbsp; · &nbsp;
  <a href="#实验看板长什么样">查看实验看板</a>
</p>
<p align="center">
  <a href="https://donghfu.github.io/fastidious-scientist/">
    <img src="docs/images/research-still-life.jpg" alt="钴蓝桌面上的玻璃烧瓶、打勾的实验卡和实验记录本" width="620">
  </a>
</p>

## 我为什么做这个 Skill

做 AI 实验时，我最怕看到这样一幕。Agent 跑了很久，来回读日志和补上下文，花掉一大串 token，最后给出一列看着不错的数字。可是真要填对照表时，才发现 baseline 和新方法用了不同的题单或 checkpoint。另一轮对话问起这组结果，连当时生效的配置和启动命令也拼不全。实验越多，数据之间越难对上。

我把最费时间的核对提前了。Agent 先读代码、配置和实验记录，确认项目正在研究什么，再把相应的目录、证据和注意事项写到交接文件。每次开跑前，我先看它列出的流水线、数据集、模型、benchmark 和逐项生效的超参。确认后才能启动。以后在对话里问进展，它先查真实日志，再把结果写回同一条看板和实验日志。换 Agent 时，启动命令、对照口径和结果出处都能顺着找到。

## 实验看板长什么样

![PROPS Lab 实验总览，包含运行计数、评测曲线、当前实验和 checkpoint](docs/images/props-lab-dashboard.png)

这是我在 PROPS 项目里用来跟踪 WebShop 和 ScienceWorld 实验的看板快照。记录包含配置、指标趋势、节点和检查点。新工作区可生成带实验列表、筛选、指标曲线与单次运行详情的静态看板。已有兼容看板的项目可接入同一份登记数据。

## 让你的 Agent 安装并初始化

把下面整段发给 Codex 或其他支持 Agent Skills 的工具。请在要交接的项目工作区里发送。

```text
请从 https://github.com/DonghFu/fastidious-scientist 安装 fastidious-scientist/ 目录中的 Agent Skill。
把这个目录放到你实际读取的用户级 Skill 目录，核对 SKILL.md，保留已有同名版本的本地改动。
安装后按 SKILL.md 初始化当前工作区。先浏览项目的代码、启动脚本、配置、评测与已有日志，
通过实际证据确认研究方向。有多个合理方向时先问我。再按各文件的职责写项目专属说明，
生成文件索引、实验登记工具和看板。初始化后告诉我入口在哪里。
```

安装后可以用一句话调用。

> 用 $fastidious-scientist 先读当前工作区并确认研究方向，再初始化为可交接的实验项目。

### 手动安装到 Codex

本地准备 Git 和 Python 3.9 或更新版本。Skill 按标准目录组织，其他 Agent 可把同一个目录安装到各自的 Skill 路径。

```bash
git clone https://github.com/DonghFu/fastidious-scientist.git
skills_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills_dir"
test ! -e "$skills_dir/fastidious-scientist" &&
  cp -R fastidious-scientist/fastidious-scientist "$skills_dir/"
```

## 初始化后去哪里找什么

| 文件或入口 | 写入的内容 |
| --- | --- |
| `AGENTS.md` | Agent 首入口。概述当前研究方向，指出交接文件和启动确认规则。 |
| `agent.md` | 项目导航。解释各目录的实际职责、代码与配置的关系，以及数据、模型、benchmark、日志和产物去哪里核对。 |
| `file-index.md` | 工作区逐文件入口，按顶层目录分组，也覆盖 Git 忽略的文件。 |
| `handoff.md` | 新实验放哪，哪些要新建或可复用，怎么登记、启动、续跑、取数和汇总。 |
| `redline.md` | 启动前必须确认的通用流程和本项目专项条目，例如固定题单哈希、模型 revision、rollout 预算与评测口径。 |
| `experiments/<ID>/task.md` | 每项实验的配置、启动确认、原始证据、逐次状态和结果。方案版本存入同目录的 `plans/`。 |
| `experiment-dashboard/index.html` | 本地可视化管理台，从同一份实验登记数据读取状态、曲线和详情。 |
| `tools/research-context.json` | 本次核对的研究方向、来源和各文件写作侧重点。 |
| `tools/experimentctl.py` | 登记、校验确认版本、同步状态和结果、汇总、重建文件索引。 |

初始化时使用的研究上下文见 [示例 JSON](fastidious-scientist/assets/research-context.example.json)。已有项目文档通过有边界的说明区块更新。不同研究的文件说明随代码和证据变化。

## 日常怎么用

**开实验。** Agent 根据实际配置准备方案并先登记。登记后向用户展示流水线、模型、数据及划分、benchmark、超参、命令、资源和输出。用户明确确认这一版后，登记工具核验版本，才领取本次启动许可。配置文件变化会使原确认失效。

**查进度或结果。** Agent 每次先查进程、调度器、日志或评测文件，再把核验时间、来源、已完成步、指标和关键产物写入同一条记录及 `task.md`。遇到来源不可达时，登记该次核验并保留上次已核实的结果。

**做对照与复现。** 新变体和独立重复使用新 ID。同方案续跑记录恢复点。汇总时注明种子、数据划分、样本数、指标定义、关键预算和 checkpoint 选择规则。具体命令在初始化后的 `handoff.md`。
