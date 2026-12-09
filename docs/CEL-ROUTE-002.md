# CEL-ROUTE-002｜完整工作流执行可靠性修复规格

## 修复边界
基线 V4.2.3。沿用原入口、路径文件、采样引擎、转译契约、评审与反向验收模块，不另建平行路由系统，不重写 sample_stimuli.py，不改变插件身份或私有范围。

## 六项缺陷审查
1. 选案与制作授权混淆：主 Skill 与封面 brief 参考都曾把单字母选择写成进入执行。修复为任务模式与授权依据分离。
2. 路径与候选编号混淆：研究路径和候选都使用 A/B/C。路径改用语义名称/键；候选继续 A/B/C，原文件名不变。
3. 路径证据口径不统一：现有研究和实验模板保留；补充 pass/partial/blocked/unverified 的最低证据。
4. 偶然刺激依赖宿主：采样脚本不联网，宿主负责 fetch。保留算法，记录快照、正文证据和脚本轨迹；无证据不标 pass。
5. 自动测试不能证明真实模型行为：新增离线工作流测试，同时保留独立会话回归；两类结果分开报告。
6. 缺少贯穿全流程的记录：扩展现有转译契约，增加单轮 JSON 账本和离线验证器；不建立长期创意库。

## 任务模式
- design_only：选择只确认方案，不授权生图。
- select_then_produce：仅在用户明确要求选案后制作时使用；选定后仅对该候选和范围授权。
- direct_produce：用户明确要求直接制作，可跳过三线。
- discussion_only：只讨论。
- implementation_only：按已确认方案实现。
- revision_only：只修订获准范围。
- qa_only：只验收。
明确的“先设计不要出成图/只讨论”优先。只说“先给 A/B/C”不等于选后生图授权。用户后续明确要求制作时，记录为新的指令。

## 路径证据
知识发现 pass：实际读取来源 URL、正文观察、机制提炼及事实/类比边界。
偶然刺激 pass：seed/服务端随机状态、来源快照 URL 与 SHA-256、freshness、抽中条目正文证据、采样器轨迹和 complete 结果。
规则突破 pass：可变惯例/假设、反事实、新规则/问题、保留的功能/价值。用户硬约束不可被标为可删除规则。
工具不可用或部分成功时标记 partial/blocked/unverified 并说明原因。实验不是每条路径的强制步骤。

## 现有结构内的实现
主入口 SKILL.md；作用域与授权 core/intent-and-constraints.md；三个 pathways 模块；偶然刺激 engines/dynamic-stimulus.md；封面任务 references/01-brief-and-modes.md；现有 translation-contract-template.md；新增 workflow-run-template.json、audit_workflow.py、test_workflow_gates.py、workflow-regression.md。验证器仅检查账本自洽，不能证明宿主真实调用工具或视觉质量。

## 验收
自动单元测试通过；真实会话 W01–W14 未执行时必须标 UNVERIFIED。保留三线开放探索、按需实验、二次元封面规范与既有调用名；不强制固定流水线、统一审美或三案融合。
