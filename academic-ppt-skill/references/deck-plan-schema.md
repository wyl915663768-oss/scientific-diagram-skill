# deck_plan.json 规范（academic-deck/v1）

## 顶层字段

| 字段 | 必需 | 说明 |
|-|-|-|
| `schema` | 是 | 固定 `academic-deck/v1` |
| `mode` | 是 | `create` / `edit` / `adapt` |
| `template` | create/adapt | 目标 PPTX 模板路径；相对路径以 plan 所在目录解析 |
| `source_deck` | edit/adapt | 实际 starting deck 路径 |
| `remove_template_slides` | 否 | create/adapt 默认 true，只移除模板示例页，不移除母版/版式 |
| `slides` | 是 | 页级计划数组 |

模式含义：`create` 从目标模板新建；`edit` 在原 deck 副本上修改指定页，保留原母版；`adapt` 将来源页内容按 `source_slide` 映射重排到目标模板，不宣称源对象字节级保留。

## 页级字段

| 字段 | 必需 | 说明 |
|-|-|-|
| `layout` 或 `layout_index` | create/adapt 建议必填 | 必须来自 `inspect_pptx.py` 的真实报告 |
| `source_slide` | edit/adapt | 来源页码（从 1 开始）；edit 中指定要修改的现有页 |
| `title` | 建议 | 页级主张，不直接粘贴论文长段 |
| `subtitle` | 否 | 只在真实 subtitle 占位符存在时写入，否则记录警告 |
| `body` | 否 | 字符串或字符串数组；数组每项为一段，保留来源数值和单位 |
| `notes` | 建议 | 该页讲解逻辑/过渡/时间提示 |
| `evidence` | 是 | 本页来源数组，封面也至少引用论文或任务材料 |
| `figures` | 否 | 图表数组 |
| `placeholder_text` | 否 | 额外文本占位符映射，键为实际 placeholder idx |
| `show_evidence_on_slide` | 否 | 默认 true，在页底添加简短来源；完整引文保存在 evidence JSON |

### evidence 项

```json
{
  "ref": "actual-paper.pdf",
  "page": 4,
  "section": "Results",
  "figure": "Fig. 2",
  "quote": "Verbatim supporting passage",
  "certainty": "high"
}
```

`quote` 用于独立复核，不替代对原 PDF 页面的查看。改写后的页级主张必须保留原始含义和限定条件。

## figures 项

| 字段 | 必需 | 说明 |
|-|-|-|
| `path` | 是 | 真实图像路径，文件必须存在 |
| `source` | 是 | 原论文/图表定位，如 `paper.pdf, Fig. 2` |
| `caption` | 否 | 与正文一致的图号和简短说明 |
| `fit` | 否 | `contain`（默认，完整等比）或 `cover`（居中裁切） |
| `box_inches` | 二选一 | `{"x":1,"y":1.4,"w":8,"h":4}`，页面内目标框 |
| `placeholder_idx` | 二选一 | 使用实际 placeholder 的位置和尺寸 |

`contain` 不裁切、不变形；`cover` 会裁去部分内容，必须检查坐标轴、图例和标注没有丢失。科学图表通常优先 `contain`。

## 完整合成示例

见 `examples/example_plan.json`。它只用于说明接口，输入模板和图片由 `examples/make_synthetic_fixture.py` 生成，不包含任何正式案例内容。
