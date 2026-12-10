# 图稿规范 JSON Schema（sci-diagram/v1）

`scripts/render_diagram.py --spec <file> --out <dir>` 读取的唯一输入。写规范时只写事实：每个字段要么来自来源材料，要么显式标记为不确定。渲染器只做确定性绘制，不做科学判断。

## 顶层

| 字段 | 类型 | 必需 | 说明 |
|-|-|-|-|
| `schema` | string | 是 | 固定为 `"sci-diagram/v1"` |
| `title` | string | 是 | 图题/图名 |
| `size_mm` | object | 是 | `{"width": 180, "height": 130}`，毫米 |
| `background` | string | 否 | `#rrggbb`，默认 `#ffffff` |
| `font_family` | string | 否 | 默认 `"Helvetica, Arial, sans-serif"` |
| `entities` | array | 是 | 图面实体 |
| `relationships` | array | 否 | 实体间关系（连线） |
| `groups` | array | 否 | 包含/分组容器 |
| `legend` | array | 否 | 图例项 |
| `annotations` | array | 否 | 子图编号、注释文字 |
| `notes` | object | 否 | 图例位置、不确定项等杂项 |

坐标单位是毫米，原点在左上角，x 向右、y 向下。字号与线宽单位为点（pt）。

## entities

| 字段 | 类型 | 说明 |
|-|-|-|
| `id` | string | 唯一，如 `e1`、`atm` |
| `label` | string | 框内主文字（基因/蛋白/通路名等），照抄来源拼写 |
| `sub_label` | string | 次要说明（如 "tumor suppressor"），可省 |
| `type` | string | 自由标注，如 `gene`/`kinase`/`complex`，仅用于可读性 |
| `shape` | string | `rect` / `rounded_rect` / `ellipse` / `hexagon` / `diamond` / `note` |
| `group` | string | 所属 `groups[].id`，表达「包含于」 |
| `x`, `y` | number | 中心坐标（毫米） |
| `width`, `height` | number | 外接尺寸（毫米） |
| `fill`, `stroke` | string | `#rrggbb` 填充/描边色 |
| `stroke_width` | number | 描边宽（pt） |
| `font_size` | number | 主文字字号（pt） |
| `text_color` | string | 文字色 |
| `dashed` | bool | 虚线边框（表示推测/非直接证据） |
| `source` | object | 溯源：`{"ref":"paper.pdf","version":"not stated; sha256:…","page":3,"quote":"原文片段","certainty":"high"}` |

## relationships

| 字段 | 类型 | 说明 |
|-|-|-|
| `id` | string | 唯一 |
| `from`, `to` | string | 引用 `entities[].id`，方向=因果/上下游方向，不可颠倒 |
| `type` | string | `activation`/`inhibition`/`binding`/`conversion`/`causal`/`flow`/`generic`/`containment` |
| `arrow_head` | string | `vee`（箭头）/`bar`（T 型抑制）/`none`/`double`/`circle`/`diamond` |
| `style` | string | `solid`/`dashed`/`dotted` |
| `color` | string | 线色 |
| `width` | number | 线宽（pt） |
| `label` | string | 边标注（如 "phosphorylates"），可省 |
| `label_offset` | array | `[dx, dy]` 毫米，标注相对线段中点的偏移 |
| `waypoints` | array | 可选 `[[x,y],...]` 毫米，强制折线路由（复杂流程图用） |
| `source` | object | 溯源对象，同上；未给出版本时记录原文件 SHA-256，不能猜版本号 |

方向映射见 `relationship-semantics.md`。默认 `arrow_head` 由 `type` 推导：activation/conversion/causal/flow→vee，inhibition→bar，其余→none。

## groups

| 字段 | 类型 | 说明 |
|-|-|-|
| `id` | string | 唯一 |
| `label` | string | 分组标题（如 "DNA damage response"） |
| `x`, `y` | number | 左上角（毫米） |
| `width`, `height` | number | 尺寸（毫米） |
| `fill`, `stroke` | string | 底色/描边（一般低饱和浅色 + 虚线） |
| `dashed` | bool | 建议 true（分组框常用虚线） |
| `source` | object | 溯源，含版本/hash、页码或片段和 certainty |

分组表达「包含/组成」，不是画箭头。子实体放在组框内部。

## legend

| 字段 | 类型 | 说明 |
|-|-|-|
| `label` | string | 图例文字 |
| `kind` | string | `edge`（连线）或 `node`（节点） |
| `color` | string | 连线/节点色 |
| `shape` | string | `kind=node` 时的形状 |
| `arrow_head` | string | `kind=edge` 时的箭头 |

图例项必须与图中实际使用的颜色/形状/箭头一一对应，不多不少（见 export-checklist.md）。

## annotations

| 字段 | 类型 | 说明 |
|-|-|-|
| `text` | string | 如子图编号 `A`、`B` |
| `x`, `y` | number | 左上位置 |
| `font_size` | number | 字号（pt） |
| `bold` | bool | 加粗 |

## 最小示例

```json
{
  "schema": "sci-diagram/v1",
  "title": "TP53 signaling",
  "size_mm": {"width": 140, "height": 90},
  "entities": [
    {"id": "e1", "label": "ATM", "shape": "ellipse", "x": 22, "y": 30,
     "width": 20, "height": 12, "fill": "#fce8e6", "stroke": "#c5221f",
     "source": {"ref": "paper.pdf", "page": 3, "quote": "ATM is activated"}},
    {"id": "e2", "label": "p53", "shape": "rounded_rect", "x": 60, "y": 30,
     "width": 20, "height": 12, "fill": "#e6f4ea", "stroke": "#188038",
     "source": {"ref": "paper.pdf", "page": 4, "quote": "p53 is phosphorylated"}}
  ],
  "relationships": [
    {"id": "r1", "from": "e1", "to": "e2", "type": "activation",
     "arrow_head": "vee", "color": "#c5221f", "label": "phosphorylates",
     "source": {"ref": "paper.pdf", "page": 4, "quote": "ATM phosphorylates p53"}}
  ]
}
```

渲染产物：`diagram.svg`（分层可编辑源文件）、`diagram.png`（300 dpi 预览）、`diagram.pdf`（从最终 SVG 实际导出；字体嵌入须独立检查）、`render_report.json`（渲染与校验报告）。

## v6 additions

`entities[].label_lines` is an optional list of display lines; retain the canonical label and source evidence. `groups[].parent` declares an explicit parent compartment. Font/stroke values in the JSON remain points, but SVG serialization converts them into mm user units. All real PNG/PDF exports derive from the final SVG, not an independent redraw. route_edges.py can add waypoints without changing endpoints/types; audit_semantics.py compares the spec with the actual manifest.
