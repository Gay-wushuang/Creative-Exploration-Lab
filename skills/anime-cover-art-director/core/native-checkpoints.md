# CEL-NATIVE-001～005 — 4.5.1 原生兼容模式执行检查点

先判定真实任务路线。只使用官方宿主工具；不调用未接通 MCP，不使用网页私有接口或额外模型 API。检查器内部调用原工作流与视觉执行审计器，返回 `trusted_execution: false`。它检查声明与本地文件完整性，不签发 Runtime 凭证，不能证明完整声明真实或拦截原生工具。禁止先写 PASS 再补证据。

## 1. 通用记录
- 使用原 `assets/workflow-run-template.json` 和 `assets/visual-execution-template.json` 作为基础，保留原字段并按此处扩展。设置 `task.output_kind` 为 `visual` 或 `nonvisual`，依据实际交付类型，不因视觉账本缺失而改称非视觉。图像生成、编辑必属视觉。新增 `workflow.native.run_id` 和视觉账本顶层 `run_id`，保持一致，任务全过程保存原始账本，跨轮不重新伪造。选择与授权遵循原任务路由和用户原始指令。
- 代码环境将插件中的 `native_checkpoint.py`、`audit_workflow.py`、`audit_visual_execution.py` 真实置于同一目录，原样运行。命令中的 `WORKFLOW`、`VISUAL`、`ROOT` 替换为真实临时文件或目录。ROOT 为当前任务专属产物目录；本地证据文件路径必须相对 ROOT，非空，不越界，最大 64 MiB。使用实际文件字节计算 SHA-256，而不是根据描述猜测摘要。
- 所有视觉任务每个适用检查点必须传入 `--visual VISUAL`，需要本地文件时提供 `--artifact-root ROOT`。非视觉任务可省略视觉账本。不执行代码或缺文件时明确标 unverified/partial，不造输出、不冒充通过。用户无需逐步骤确认。

## 2. 新探索（候选检查）
先实际加载三条研究路径、开放实验、适配和评审模块。知识发现实际打开来源正文，记录 URL、观察、机制、边界；偶然刺激按动态刺激模块获取真实来源，执行原采样器并保留实际 seed、哈希、正文和轨迹，失败不挑 seed；规则突破记录惯例、反事实、保留价值。非独立 Agent 只称流程隔离。
视觉新设计使用 `visual_exploration` 路线；完成适用的四维比较、实验和评审。实际实验记录 `visual.exploration.experiment.output`（文件相对路径）和 `artifact: {path, sha256}`，二者路径相同。`not_applicable` 仅限真实无信息价值的具体理由，不可替代失败。候选在两份账本中采用一致 ID 和 core；视觉候选保存 `core, art_style, medium, structure, technique, visible_evidence, failure_modes`。用户素材、文案、规格及禁止项进入原约束字段；不得混入未选方案。完成后 workflow.stage=review 或 awaiting_selection，visual.stage=review。

```
python native_checkpoint.py candidates WORKFLOW --visual VISUAL --artifact-root ROOT
```
保存真实脚本返回的 `candidate_bindings`，只在通过后发布完整探索候选。它绑定研究路径、评审、视觉探索记录、候选契约及约束。失败先补缺项；完整探索请求受阻只提供明确标注的部分探索草案，用户明确接受降级才可继续，不因此升级研究状态。简明展示真实来源/观察、抽中条目与 seed、实验观察及运行等级。

## 3. 制作预检
用户选择字母按任务模式判定是否有授权；仅选择不自动授权，明确“按 C 出图”按同一选定候选制作，不重新探索。沿用原始候选与研究记录，完整探索须保留原文件、约束及评审，不重写实验。经明确授权后在同一 run 中更新 workflow.task.mode 和 visual.mode 及 execution 授权字段，保留用户原指令。workflow.stage=authorized，execution.status=authorized，visual.stage=selected 或 producing，visual.authorization.confirmed=true，instruction 与 workflow.execution.instruction 一致。
- 选案制作：`workflow.native.contract` 为已选视觉候选完整对象（非视觉则工作流候选对象），`published_binding` 为候选检查返回的该候选摘要；视觉候选 ID 与 core 和原候选一致。保留原视觉 exploration 字段。完整研究不能缺原绑定；草案只有在用户明确接受部分探索后填写 `native.degraded_acceptance` 原话，仍保持 partial。
- 直接制作或局部修改：使用适用的非探索路线，`task.path_scope=[]`（只在确实不需要新研究时）；`native.contract` 记录实际已确认契约，视觉契约仍含七项字段。无选案则无需候选摘要。不擅自改动人设、文字或范围。纯布局 `layout_only` 禁止生图/重绘。

```
python native_checkpoint.py production WORKFLOW --visual VISUAL --artifact-root ROOT
```
仅在预检通过、用户授权真实存在时制作。将脚本实际返回的 `preflight_binding` 存入 `workflow.native.preflight_binding`，禁止生产后倒填预检。脚本拒绝不一致声明，不具备宿主级生图拦截。

## 4. 实际产物与交付
原生工具可能先显示图片；显示不等于验收通过。必须实际观察产物，按原 QC 与反向转译对照契约。核心退化或硬约束失败时按同案修复或披露。不能查看实际图像、没有可访问文件或宿主无法运行检查器时，标待验收，不声称正式 PASS。
最终视觉文件记录在 `workflow.native.output_artifact: {path, sha256}`。真实制作动作记录于 `visual.actions`，追加 `preflight_binding` 与 `output_sha256`，保留原动作字段及组件/排版专项证据；图像生成 kind=image_generate，编辑 kind=image_edit，布局 kind=layout。`workflow.qa.artifact_sha256` 和 `visual.qa.artifact_sha256` 必须对应实际同一文件。原 QA 字段逐项真实填写；结构、文案、身份、规格的 not_applicable 必须提供实际不适用原因。交付时 workflow.stage=delivered、execution.status=complete、visual.stage=delivered，只在实际 QA 通过时记录 pass。

```
python native_checkpoint.py delivery WORKFLOW --visual VISUAL --artifact-root ROOT
```
原生结果已显示而检查失败时报告实际限制，不把成图伪装成验收合格。所有输出的摘要仅为内容一致性校验，不能证明原生工具调用、模型独立性、真实用户授权或审美结论。真实 MCP 未接通时始终 Native，绝不标 Strict。
