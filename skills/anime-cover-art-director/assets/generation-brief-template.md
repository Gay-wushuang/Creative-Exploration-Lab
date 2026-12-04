# 生成简报模板（内部使用，不向用户展示工具参数或验收清单）

```yaml
kind: "[实际用途]"
ratio: "[实际比例]"
reference_roles: "[按实际素材与身份绑定；无则省略]"
text_verbatim: "[逐字清单及层级；无则省略]"
composition:
  focal_point: "[所选方案实际焦点]"
  subject_size: "[按用途和所选方案；无则省略]"
  subject_position: "[按用途和所选方案；无则省略]"
  title_layers: "[实际文字与画面关系；无则省略]"
visual_concept: "[核心创意及实际表达]"
visual_style: "[所选艺术逻辑及适用的具体形式]"
art_medium: "[所选媒介]"
design_technique: "[所选技法与信息组织]"
colors: "[按方案；无则省略]"
locked: "[实际确认的文字、素材、结构及其他变量]"
forbidden: "[实际禁止项]"
```

所有槽位仅按任务和确认方案填充，不可将占位符渲染进图；不预填人物焦点、比例、位置或标题穿插。常规生成简报只传递成图所需内容，不把内部验收口径、回归测试、评分或 checklist 塞回创意提示词。生成后独立按 `../references/05-quality-control.md` 验收；用户只需选案，无需重写提示词。
