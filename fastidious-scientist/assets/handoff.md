# 实验交接

## 开实验

1. 从 [项目导航](agent.md) 找运行入口和原方案，核对当前代码、配置及资源。明确本轮比较改变哪项，记录哪些资源复用、哪些需要新建，以及证据位置。
2. 优先引用可校验的代码版本、数据划分、模型、固定 benchmark 和共享环境。新方案或独立重复运行使用新的实验 ID 和输出目录。已经确认的同方案续跑沿用原 ID，记录实际恢复点、命令及输出。若启动方案变化，先登记新版本。并行变体分别使用独立 ID。
3. 用 [方案模板](tools/experiment-plan.example.json) 记录完整参数后先登记。项目使用远端训练时，本地实验目录保存日志和配置，真实输出位置写入方案。

```bash
python3 {{CTL}} register EXP_ID --plan /path/to/plan.json
```

登记后生成实验目录内的 task.md 和 plans/，并在 [实验管理台]({{DASHBOARD}}/index.html) 标为待确认。然后按 [redline.md](redline.md) 向用户报告方案。批准绑定本次登记的版本及可读配置文件哈希。

## 确认并启动

用户明确确认后，记录原话与对应版本，将返回的工作目录和命令交给当前运行环境。

```bash
python3 {{CTL}} approve EXP_ID --revision REVISION --reply '用户确认原话'
python3 {{CTL}} claim-launch EXP_ID --revision REVISION
```

核对进程、作业 ID、第一次有效日志以及实际生效配置。批准后的无人值守重试条件写入这次方案，按获批范围执行。首次启动失败或超出已批准的恢复范围时，先同步实际状态，再重新走确认流程。

## 查询、登记结果与汇总

每次接到进展、显存、报错、评测、预计完成时间或对照结果查询，先在日志、scheduler、评测文件或原始数据源核验，再更新看板和 task.md，然后答复。运行中读取日志位置与方式见项目导航和该实验方案。监控起止和通知频率按用户当前授权执行。

```bash
python3 {{CTL}} observe EXP_ID --snapshot /path/to/check.json
python3 {{CTL}} summary
python3 {{CTL}} index
```

核验文件使用以下结构。运行状态可用 running、completed、failed、interrupted、stopped。有实际数值才填写指标。没有新指标时仍记核验时间和来源。步骤指标按 step 合并，汇总用当前快照与 task.md 引证。

```json
{
  "observed_at": "2026-01-02T15:04:00+08:00",
  "access": "verified",
  "sources": ["node:path/to/metrics.jsonl"],
  "status": "running",
  "summary": "步骤 5 已完成，正在生成第 6 步。",
  "progress": {"step": 6},
  "metrics": {"validation_accuracy": 0.42},
  "steps": [{"step": 5, "validation_accuracy": 0.42}]
}
```

来源不可达时使用 `access: unavailable`，填写核验时间、尝试的来源和 note。看板会保留上次验证通过的指标。汇总结果时注明 benchmark 划分、题数、指标定义、检查点或种子、状态和核验时间。对照时同时记录预算及关键配置差异。

首次启动后可在核验文件登记 `effective_config` 实际生效配置与 `artifacts` 产物位置。恢复时追加 job ID、检查点和恢复日志证据。

工作区约定变动时，更新 agent.md 的导航并刷新索引。task.md 中可在工具维护区块外添加分析或复盘。
