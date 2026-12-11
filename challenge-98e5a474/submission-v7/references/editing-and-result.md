# 保留源文件的编辑与 result.json 合同

## 一、SVG 原位编辑

`edit_svg.py` 只修改 edits JSON 指定的元素；原 SVG 永不覆盖。编辑针对稳定 `id`，因此先解析 SVG 并列出目标元素的 ID、文本、属性和所在图层。

### edits JSON

```json
{
  "edits": [
    {
      "id": "node-p53",
      "action": "set_text",
      "value": "phospho-p53",
      "source": "actual-source.pdf, p. 4, Fig. 2",
      "reason": "Match the phosphorylated state stated in the source"
    },
    {
      "id": "edge-p21-cdk2",
      "action": "set_relation",
      "relation": "inhibition",
      "direction": "forward",
      "source": "actual-source.pdf, p. 5",
      "reason": "Replace the incorrect activation arrow with a T-ended inhibitor"
    },
    {
      "id": "node-atm",
      "action": "move",
      "dx": 8,
      "dy": 0,
      "source": "layout correction",
      "reason": "Remove overlap without changing scientific content"
    },
    {
      "id": "legend-activation",
      "action": "set_attr",
      "name": "fill",
      "value": "#D55E00",
      "source": "figure style requirement",
      "reason": "Use the declared activation colour"
    }
  ]
}
```

支持动作：

| action | 必需字段 | 行为 |
|-|-|-|
| `set_text` | `value` | 修改目标 text/tspan；组必须仅包含一个 text，否则要求精确 ID |
| `set_attr` | `name`, `value` | 修改一个 SVG 属性；禁止改 `id` |
| `move` | `dx`, `dy` | 默认在父坐标系平移（前置 transform）；space=local 时追加 |
| `set_relation` | `relation`, `direction` | 激活/因果为箭头，抑制为 T 型端，结合/关联无方向 |
| `remove` | — | 只从编辑副本删除指定元素 |

`set_relation.direction` 为 `forward|reverse|none`。reverse 把关系端点移到连线起点，不翻转科学实体本身。所有编辑先按顺序完整试运行；不存在或已由前序操作删除的目标会失败。输出使用独立文件；若复用旧输出路径，失败不代表那个旧文件属于当前操作。

关系目标是具体连线，或仅包含一条候选连线的组。遇到含 stroke 的样式表时，必须依据实际源样式提供 `color`，例如 `"color":"#0072B2"`。新端型同时写入行内优先级声明，覆盖旧类选择器端型；若已有同名 marker 内容不同，则创建不同 ID，保留旧 marker，不改变其他连线。

`move` 的 dx/dy 是父坐标系单位，不一定是整张画布单位；已有祖先 transform 仍然生效。若需要原有局部坐标系语义，显式加入 `"space":"local"`。非有限数值会失败。

### 保留范围与限制

- 保留：原文件、未修改 XML 子树、元素 ID、图层、元数据和未指定的属性。
- 不保证：字节级不变、XML 空白和属性顺序不变。ElementTree 会规范化序列化格式。
- 修改文本后必须重新渲染检查换行和遮挡；脚本不能替代视觉检查。
- 完整 text 替换会清除原文字与 tail，把新文字写入原先第一段可见文字的位置；保留 tspan 的定位、样式和 ID；工具写 warning，需检查排版。只修改指定 tspan 时，其外部 tail 与兄弟标签不变。
- 非 SVG 原件：优先使用可编辑原始格式。PDF/PNG 重绘必须记录转换与信息损失，不能称为源对象完全保留。

## 二、result.json

先复制输入合同/模板，再填值。保留 `case_id` 和 `output_contract` 的所有原始键；未知字段原样保留，额外信息使用不冲突的新键。

示例（字段名仅示意，运行时以实际合同为准）：

```json
{
  "case_id": "actual-case-id",
  "figure_svg": "figure03_edited.svg",
  "figure_png": "figure03_edited.png",
  "figure_pdf": "figure03_edited.pdf",
  "status": "partial",
  "sources": [
    {"ref": "actual-source.pdf", "page": 4, "quote": "verbatim supporting passage"}
  ],
  "uncertainty": [
    "PDF text selectability could not be checked because the runtime lacks the required tool"
  ],
  "change_log": [
    {"target": "edge-p21-cdk2", "before": "activation", "after": "inhibition",
     "source": "actual-source.pdf, p. 5"}
  ],
  "artifacts": {
    "manifest": "entity_relationship_manifest.json",
    "changes": "figure03_edited.changes.json",
    "validation": "validation_report.json"
  }
}
```

产物路径优先使用相对 `/app/output` 的路径。`status` 必须与文件实际状态一致；`success` 只用于合同要求的文件全部存在且必要检查已完成的情况。校验通过只代表结构与文件检查通过，不代表科学内容已由来源证实。
