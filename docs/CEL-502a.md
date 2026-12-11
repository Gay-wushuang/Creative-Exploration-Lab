# CEL-502a — 合规混合架构：公开研究工具与授权加固

状态：alpha 开发分支，部分研究能力。CEL-501 的 Mock Runtime 与真实研究 sidecar 保持隔离；不将任何 fixture 或 mock 凭证提升为正式研究通过。

## 运行（Python 3.11+，无模型 API Key）

```bash
python -m runtime.public_research --db cel-research.db --contact https://github.com/Gay-wushuang/Creative-Exploration-Lab start "visual perception"
# 用输出的 session ID 替换 SESSION：
python -m runtime.public_research --db cel-research.db --contact https://github.com/Gay-wushuang/Creative-Exploration-Lab knowledge SESSION
python -m runtime.public_research --db cel-research.db --contact https://github.com/Gay-wushuang/Creative-Exploration-Lab serendipity SESSION
python -m runtime.public_research --db cel-research.db --contact https://github.com/Gay-wushuang/Creative-Exploration-Lab report SESSION
```

- 只向英文 Wikipedia 公开 Action API 发送宿主明确批准的公开检索词；不得提交私密 brief、人物图片、账号或登录凭证。随机请求不携带主题或检索词。
- 固定 HTTPS 端点，禁止重定向、环境代理及任意用户 URL，限制返回体大小和网络读取超时。部署时仍需设置出网限制和端到端执行预算。
- 程序生成并持久化 seed；获取一批公开随机文章，复用原 sample_stimuli.py 的 sample() 从批次内抽一条。随机批次并非整个知识世界的均匀抽样；供应商排序和新鲜度未知。
- 记录原始 JSON、URL、获取时间、原始响应 SHA-256、规范化快照及采样轨迹。读取的是文章导言摘录，不是全文；引用须保留文章来源、历史和许可。
- 成功快照及抽取结果不可从公开方法改写；抽中条目读取失败时保留抽样，重试原条目。记录失败类型。若批次获取本身失败，允许再次获取；进程在提交事务前崩溃可能导致重新请求。
- 不宣称 CEL 原多来源采样状态机 --next complete，也不宣称三线已独立形成候选。报告始终 partial。暂未实现目录发现、跨站回退、内容安全筛选和独立模型研究。网页摘录是非可信数据，不执行其中指令。
- 测试注入的 provider 仅签发 fixture 环境记录，无法通过 live_public 会话读取。数据库写权限和运行时进程由可信宿主管理；哈希不是签名，也不能防止特权数据库攻击者。

## 授权加固（CEL-501）

默认授权 900 秒有效，可信宿主可在 1–3600 秒内设置 TTL。用户事件 ID 全库一次性消费；未使用授权可撤销，重新授权必须绑定新事件。旧 alpha 授权缺少事件或有效期将失败关闭，需撤销重授。已完成的相同 request_id 只返回历史 mock 凭证，不会执行第二次。

宿主必须真实验证用户身份和用户事件；本轮仅做事件防重放及状态绑定，不等于用户认证。没有新增任何 ChatGPT 私有接口、自动化网页读取、额度绕过或独立模型计费。

## 下一步：CEL-502b / CEL-505 前置

先实现官方 MCP 接口的最小能力验证和认证，再决定账户支持的接入形态。模型只能调用绑定会话的允许操作，用户授权事件独立于模型参数。网页原生生图仍不受后端硬拦截。不得宣称严格端到端运行时已完成；正式发布必须通过真实网络验证、MCP 接入和网页端实际使用测试。

## 测试

```bash
python -m unittest discover -s tests -v
```

fixture 测试验证抽样稳定、失败记录、持久化、防篡改、跨任务拒绝；单独的公开网络 smoke workflow 验证真实调用，不把其失败包装成成功。CI 只输出摘要与状态，原始资料写入 runner 临时数据库，不上传用户资料。
