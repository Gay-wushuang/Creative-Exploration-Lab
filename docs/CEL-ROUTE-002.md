# CEL-ROUTE-002｜完整工作流执行可靠性修复规格

## 1. 修复范围

基线为 Creative Exploration Lab V4.2.3。此次修复沿用现有目录、文件职责和运行方式：主入口仍是 `skills/anime-cover-art-director/SKILL.md`；任务作用域仍由 `core/intent-and-constraints.md` 解释；三个探索路径仍分别位于 `pathways/`；开放采样继续由 `engines/dynamic-stimulus.md` 与 `scripts/sample_stimuli.py` 协作；转译契约、候选评审、反向验收继续复用现有模块。

不另建一套并行路由系统，不重写采样算法，不改变插件 ID/名称/私有范围，不建立视觉基因库。

## 2. 六项缺陷审查

| ID | 审查结论 | 现有依据 | 修复方向 |
|---|---|---|---|
| R002-01 选案/制作授权混淆 | 确认 | 主 `SKILL.md` 与 `references/01-brief-and-modes.md` 都把单字母选择写成进入执行 | 区分 design_only、select_then_produce、direct_produce、discussion_only、implementation_only、revision_only、qa_only；选择与制作授权分开 |
| R002-02 路径/候选编号混淆 | 确认但不需重命名文件 | 主 Skill、README、路径文件和回归文档把研究路径叫 A/B/C；候选方案也叫 A/B/C | 路径使用语义名称/键；候选继续使用 A/B/C；保留既有文件名与插件调用名 |
| R002-03 路径证据口径不统一 | 部分确认 | 三路径说明、研究模板和实验模板已经存在，但缺少共同的 pass/partial/unverified 判定口径 | 为现有三路径补最小证据字段，使用现有实验与转译机制，不强制每线做实验 |
| R002-04 B 路径依赖宿主执行 | 边界问题确认 | `sample_stimuli.py` 明确不联网，宿主负责 fetch 与回填；本地脚本不能证明宿主真的读过网页 | 保留现有采样算法，明确宿主证据与状态机轨迹；无真实证据不得 pass |
| R002-05 测试覆盖不能证明模型行为 | 确认 | 现有 `test_sampling.py`、`test_visual_contract.py` 是离线测试；Markdown 回归需真实会话执行 | 新增工作流单元测试，并保留人工会话回归，分别报告自动测试与宿主行为 |
| R002-06 缺少贯穿全流程的单轮记录 | 确认 | `translation-contract-template.md` 已有局部执行契约，但未结构化记录授权和 QA 状态 | 扩展现有模板，新增单轮 JSON 账本与 `audit_workflow.py`，不作为长期创意数据库 |

## 3. 任务模式与授权

- `design_only`：只设计。选择 A/B/C 仅确认方案，不授权生图。
- `select_then_produce`：用户明确要求选案后制作；选择指定候选后可按确认范围执行。
- `direct_produce`：用户明确要求直接制作，不强制先探索。
- `discussion_only`：只讨论，不制作。
- `implementation_only`：按既定方案实现，不重开探索。
- `revision_only`：只修订获准范围。
- `qa_only`：只验收，不擅自重设计或制作。

“先设计不要出成图”优先于任何默认流程。只说“先给 A/B/C”不等于授权选案后生图。用户另行明确要求“现在按 B 出图”时，记录为新的明确指令。选案确认只锁定其实际确认范围。

## 4. 研究路径与候选命名

路径不再使用 A/B/C 字母标识，改用完整名称及账本键：
- `knowledge_discovery`：知识发现路径；
- `serendipity`：偶然刺激路径；
- `transformation`：规则突破路径。

最终交付候选仍使用方案 A/B/C。路径文件名保持不变，避免破坏既有引用。

## 5. 最低证据与状态

路径状态：`not_started`、`pass`、`partial`、`blocked`、`unverified`、`not_applicable`。

- 知识发现 pass：至少一个真实读取的来源 URL、正文观察、提炼机制。
- 偶然刺激 pass：seed 或服务端随机状态、真实来源快照 URL 与 SHA-256、freshness、已读取条目正文证据、采样器执行轨迹与 complete 结果。
- 规则突破 pass：可变惯例/假设、反事实、新规则/问题、保留的功能/价值。用户硬约束不可被标记为可删除假设。
- partial/blocked/unverified/not_applicable：必须说明限制或原因。搜索摘要、模型自述、思想实验不能冒充已读取网页、已运行脚本或真实用户验证。

不要求每条路径都进行实验。只有实验有信息价值且工具可用时才执行，沿用 `experiment-sandbox.md` 和 `experiment-record-template.md`。

## 6. 现有结构内的实现文件

- `SKILL.md`：总入口任务模式、路径命名、选案与制作授权分离。
- `core/intent-and-constraints.md`：确认作用域与 CEL-ROUTE-002 授权规则。
- `pathways/*.md`：保留三种起点，改用语义名称并写清证据边界。
- `engines/dynamic-stimulus.md`：明确偶然刺激路径的宿主证据要求；不改 `sample_stimuli.py` 算法。
- `references/01-brief-and-modes.md`：修复封面任务中的旧授权规则。
- `assets/translation-contract-template.md`：加入任务模式、选案状态和执行授权。
- `assets/workflow-run-template.json`、`scripts/audit_workflow.py`：提供可选的单轮机器可读账本及离线检查。
- `tests/test_workflow_gates.py`、`tests/workflow-regression.md`：分别覆盖可自动验证的契约和真实宿主行为。

## 7. 验收边界

自动验证器只能检查账本字段与声明的一致性，不能证明模型真的访问了来源、运行了工具、生成了图片或完成了盲测。自动单元测试通过不代表模型行为通过。真实插件会话须按 W01–W14 留存工具轨迹与独立评审；未运行项标为 UNVERIFIED。

修复保持三线探索开放性：路径可回溯、交叉验证或按用户范围缩小；不强制固定研究流水线、固定审美、三案融合或长期偏好统计。
