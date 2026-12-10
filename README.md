# Source-bound scientific figures

面向 Bohrium Playground `challenge-98e5a474` 的可复用 Agent Skill：从真实科研材料生成或编辑可溯源、可继续编辑的关系示意图与数据图表，并交付真实 SVG/PNG/PDF、来源记录、变更记录和机器可读验证结果。

## 相比上一版的实质改进

- 示意图：支持激活箭头、抑制 T 型端、结合/包含等关系，以及实体重叠和图例一致性校验。
- 编辑：新增 `edit_svg.py`，按稳定元素 ID 修改文字、属性、位置与关系，保留原件和未修改对象，输出逐项变更记录。
- 图表：新增多序列 scatter/line/bar、数值/类别横轴、误差列、色盲安全配色，以及逐点 CSV 行号映射。
- 导出与交付：新增已有 SVG 的 PNG/PDF 导出器，以及合同字段、文件存在性、SVG 结构、PDF 可选文字的最终校验器。

这些工具负责确定性的绘制与检查；科学实体、关系和数值仍须由 Agent 回到实际来源逐项核对。

## 文件

```text
SKILL.md
scripts/render_diagram.py       # 新示意图：SVG + PNG + PDF + 校验
scripts/edit_svg.py            # 保留源结构的定向 SVG 编辑 + 变更记录
scripts/render_chart.py        # 真实 CSV 驱动图表 + 数据映射
scripts/export_svg.py          # 已有 SVG 的真实 PNG/PDF 导出
scripts/validate_outputs.py    # 最终合同和产物检查
references/                    # 规范、关系语法、编辑合同与导出清单
examples/                      # 明确标注为合成接口示例的输入
```

## 依赖

- Python 3.10+。
- `render_diagram.py` 的 SVG 输出仅需标准库；PNG/PDF 预览需要 matplotlib。
- `render_chart.py` 需要 matplotlib。
- `export_svg.py` 需要 CairoSVG、rsvg-convert 或 Inkscape 之一；没有可用后端时会失败并如实报告，不伪造导出件。
- 最终 PDF 文字检查优先使用运行时的 `pdftotext`。

## 最小示例（合成数据，非正式案例结果）

```bash
python3 scripts/render_diagram.py --spec examples/example_spec.json --check
python3 scripts/render_diagram.py --spec examples/example_spec.json --out /tmp/sci-example

python3 scripts/edit_svg.py --input /tmp/sci-example/diagram.svg \
  --edits examples/example_edits.json --output /tmp/sci-example/edited.svg

python3 scripts/export_svg.py --input /tmp/sci-example/edited.svg \
  --out /tmp/sci-example/edited --dpi 300
```

正式运行时必须从 `/input/case.json`、`task.md` 和真实材料构建输入，不得把示例当作科学答案。
