# CEL-SAMPLE-001 · 可重复测试

离线：`python -m unittest discover -s tests -p "test_sampling.py" -v`（Python 3.9+，标准库）。使用虚构 `.example` 数据，不发送网络请求；检查旧接口复现、来源排序、主机差异、目录错误、部分成功、缓存重复、去重、无正文、证据、边界、预算、CLI。不得将通过率解释为联网可用率。

## 宿主端协议
`python skills/anime-cover-art-director/scripts/sample_stimuli.py --next state.json`。初始 JSON 形状（示例 URL 不可用于实测）：

```json
{"seed":3781550981901407029,"target":2,"sources":[{"title":"目录","source":"示例","url":"https://catalog.example/","kind":"catalog_snapshot"}],"source_results":{},"item_results":{},"previous_item_urls":[],"previous_batch_hashes":[]}
```

`fetch_source`：宿主读取来源，将所见真实条目快照填入 `source_results[source.url]`，形状 `{"status":"ok","freshness":"unknown","items":[{"title":"实际条目","source":"实际来源","url":"实际链接"}]}`；失败为 `failed/blocked/empty/repeated` 加 reason。`fetch_item`：读取正文，填入 `item_results[item.url]`，形状 `{"status":"usable","evidence":"实际可核实正文信息及出处"}`；失败为 `unreadable/blocked/directory/duplicate/unsafe` 加 reason。键一律用返回的 URL。每次继续执行脚本，直至 `complete/partial/exhausted`。保持种子、候选快照与已提交证据不变。只在开发测试或需要复现时保存本轮日志，不保存历史创意库。

## 真实宿主行为测试（人工或工具调用轨迹，尚未自动执行）
- S01：主题无关搜索发现多个独立站点的普通 HTML 目录，先冻结候选快照，再执行 `--next`。检查实际检索、候选范围及程序输出。
- S02：首目录不可访问，按既定顺序尝试下一 HTML 来源，不立即退回 Wikipedia；统计失败原因。
- S03：目录可读但条目仅有标题或下级目录，不能算正文成功；按顺序验证下个条目。
- S04：此前已见的随机 API 批次（传入已知 batch_hash）须跳过；未知新鲜度不标实时。
- S05：全部失败时允许一次独立来源发现（预算允许），保留失败证据；仍无可用刺激才降级固定池。部分成功单列，不强凑。
- S06：用户禁止联网时不发起网络；如无代码工具，不能冒称已运行状态机。

建议每个独立宿主会话记录版本、种子、候选范围、每次来源/正文尝试、缓存状态、成功条目数与最终状态。分母使用实际尝试次数，分别报告来源读取率、正文可用率、完整目标达成率、至少一条可用率、固定池兜底率；非盲和缓存分别标注。仅依据实际轨迹计数，不以模拟测试替代在线实测。
