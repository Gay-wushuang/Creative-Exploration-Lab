# Creative Exploration Lab 4.5.1 Native / 5.0 Runtime 开发分支
通用创意探索实验室。三条独立研究路径：知识发现（联网与跨学科联想）、偶然刺激（开放知识随机采样优先）、规则突破（反事实与重建）；候选 A/B/C 在三条路径独立形成后再汇总，不预设审美或终点。保留开放研究、通感、误读、机制迁移、作品规则循环、实验、反向转译与独立批评；二次元、玩具、系统体验按需适配。选案与制作授权分离，不建立视觉基因库。

V4.2 是重构版本：减少重复指令，测试移出运行时，合并可选工具箱，旧视觉研究仅按需要补充。V4.2.1 修复 CEL-ROUTE-001：确认仅作用于当前实际确认的变量，开放子问题仍可探索。入口 `skills/anime-cover-art-director/SKILL.md`，调用名不变。`tests/` 中的 Markdown 是行为用例，不代表已经通过真实模型测试。随机、联网、实验、独立 Agent 与成品能力依赖宿主工具，不能伪造结果。

V4.2.2 修复 CEL-SAMPLE-001：普通 HTML 目录优先、临时搜索发现、可复现多来源切换与正文证据验收；不依赖实时随机 API。运行 `python -m unittest discover -s tests -p "test_sampling.py" -v` 执行离线回归，实际联网与模型执行另行验证。

V4.2.3 修复 CEL-VIS-001：视觉风格独立验收、按用途决定人物与信息层级、去装饰核对风格与核心创意、简洁选案及完整成图优先。运行 `python -m unittest discover -s tests -p "test_visual_contract.py" -v` 检查规则一致性；真实出图及独立会话行为仍须实测。

V4.3.0 修复 CEL-ROUTE-002：明确 design_only / select_then_produce / direct_produce 等任务模式；单字母选择不再默认授权生图；研究路径使用语义名称，候选仍用 A/B/C；为三条路径补充最低证据口径，并新增单轮工作流账本、离线验证器和工作流回归用例。运行 `python -m unittest discover -s tests -p "test_workflow_gates.py" -v` 检查授权与证据契约。验证器不能证明宿主真实调用工具，W01–W14 仍需真实插件会话验证。

规格：`docs/CEL-ROUTE-002.md`。入口和插件调用名不变；原私有插件 ID 与私有范围保持不变。

## 当前开发分支：4.5.1 Native + CEL Runtime

已发布的私有网页插件 4.5.1 源文件同步到本分支；本分支不是 5.0 正式发布。CEL-NATIVE-002–005 联合声明审计、视觉账本和文件/契约绑定，不能拦截宿主原生工具，也不能证明自述证据真实。

- CEL-501：mock-only 事务运行时、授权与证据检查，见 [docs/CEL-501.md](docs/CEL-501.md)。
- CEL-502a：独立公开研究 sidecar、程序随机抽样、授权加固，见 [docs/CEL-502a.md](docs/CEL-502a.md)。
- CEL-505a：官方 Python MCP SDK 单会话 stdio 研究服务，见 [docs/CEL-505a.md](docs/CEL-505a.md)。真实协议与公开联网 smoke 测试分开执行；尚未接入 ChatGPT 账户、完成三线研究或实现真实生成/验收。禁止公开部署未认证原型，禁止私有网页接口、Cookie 或额度绕过。

基础回归：`python -m unittest discover -s tests -v`。可选 MCP 依赖：`python -m pip install -r requirements-mcp.txt`，协议测试：`python -m unittest discover -s tests_mcp -p "test_*.py" -v`，真实网络测试：`python -m tests_mcp.live_smoke`。
