---
name: source-bound-scientific-figures
description: >
  当需要依据真实科研材料生成或编辑可溯源、可继续编辑的机制图、关系示意图、流程图、结构图或数据图表，
  并交付 SVG 源文件与真实 PNG/PDF 预览时使用。适用于论文图、figure03 生物机制、source-bound schematic、
  editable_relationship_schematic、source-preserving SVG edit、CSV 驱动图表、图例与数据映射核验、导出检查。
  不用于统计方法选择与显著性检验、海报封面设计、艺术插画、论文正文写作或文献综述。
---

# 来源约束的科研图稿生成与编辑

目标是把真实材料转成科学上成立、可逐项溯源、可继续编辑的图稿。导出成功不等于科学正确；每个实体、关系、数值、单位和方向都要能回到来源，并由实际预览检查图面。

## 不可妥协的规则

1. 不编造来源中不存在的实体、基因名、浓度、时间点、单位、数值或关系；缺失内容标为 unresolved。
2. 连线 `from` 是原因/上游，`to` 是结果/下游。抑制、激活、结合、包含不得互换；关系映射见 `SKILL_DIR/references/relationship-semantics.md`。
3. 一级来源和实际数据优先于文件名、领域标签、二手摘要或预期答案。输入含 `own16rubric` 时原样保留，不改写、不代替官方评分。
4. 编辑已有图时保留原件和未涉及对象，不用整张重画冒充 source-preserving edit。
5. 诚实记录缺失、矛盾、假设、未验证项和失败。不得声称未运行的导出、检查或对照已经完成。

## 本题具体工作单

以运行时实际提供的 `task.md`、`case.json`、原材料和 `environment/resources.yaml` 为准；本题工作单标为 `editable_relationship_schematic` 时，按以下边界执行：

- `figure03` 的生物实体与关系优先依据原始、一级生物学来源；不能用文件名、二手总结或猜测补齐机制。
- 数据图表只使用实际提供的源数据与原始字段；不从图片估读值来冒充原始数据，不擅自聚合或重算统计量。
- 若输入含 `own16rubric`，原样保留，不改写、不代替官方评分，也不把评分文本变成科学结论。
- 交付真实可编辑 SVG，以及任务要求的真实 PNG/PDF；编辑任务必须保留原 SVG 并提供逐项变更和保真记录。
- 文本引文匹配、结构校验或导出通过都不是科学正确性的充分条件。还要核对关系方向、类别、数据映射和上下文；把无法判断的科学内容交给实际可用的原生判断流程并记录不确定性。

评分维度与产物之间的核验对应见 `references/rubric-coverage.md`。此映射说明如何留下可复核证据，不代表任何分数或对照结果。

## 路径与预算

- 本题平台将 Skill 安装在 `/skills/weekly-skill`；运行前设 `SKILL_DIR=/skills/weekly-skill` 并确认 `$SKILL_DIR/SKILL.md` 存在。脚本只从此目录调用，不依赖当前工作目录，也不查找作者电脑上的路径。
- 原始输入通常为 `/input/case.json`、`/input/task.md` 及其材料。草稿在 `/app/work`，最终文件在 `/app/output`。
- 预算为 64 次模型请求、900 秒、每次响应含推理最多 16384 token。前三分之一预算内先保存一套诚实的部分结果；随后增量完善，最后再校验，不在末尾一次性写全部产物。
- 若提供 `environment/resources.yaml`，先读取实际可用工具与版本。记录实际使用的渲染器和失败信息，不假设软件存在。

## 执行流程

### 1. 读合同与真实材料

读取 `case.json`、`task.md`，记录 `case_id` 和工作单类型。原样记录 `output_contract`/`outputContract` 的全部字段及模板；`result.json` 必须保留 `case_id` 和这些原始键，不改名、不遗漏。

立即建立合同占位与真实输入哈希清单，已有 result 的值不会被覆盖：

```bash
python3 "$SKILL_DIR/scripts/scaffold_case.py" --case /input/case.json \
  --input-dir /input --output-dir /app/output --inventory /app/work/case_inventory.json
```

合同字段的 `null` 只是未完成占位，交付前必须替换为实际产物或按合同说明缺失。不要用占位值宣称完成。

列出材料文件并逐个读取：PDF 用 `pdftotext` 提取文字，同时渲染相关页面检查图形；表格读取真实列名、单位、缺失值和行号；已有 SVG 检查元素 ID、图层和文本；只有图片时用可用视觉工具检查。不要凭文件名猜测内容。

### 2. 建立可核对的科学清单

在 `/app/work/entity_relationship_manifest.json` 写实体、关系、数据和约束，最终复制到 `/app/output`。每个实体/关系/数据点必须带：

```json
{"source": {"ref": "actual.pdf", "page": 3, "quote": "supporting source text"},
 "certainty": "high|low|unresolved"}
```

同时建立 `sources` 清单，为每份材料记录原始文件名、来源中明确给出的版本（没有就写 `not stated`）、实际文件 SHA-256、读取/抽取方式和页码或表格范围。每条元素证据引用这个清单中的 `ref`；版本号不明时用哈希标识文件版本，不要猜。照抄原文名称、数值和单位。直接证据、解释和假设分开记录；来源不支持方向时用无方向结合/关联，不自行补方向。数值不做未声明的舍入、归一化或聚合。结果中记录实际使用工具版本；`human_review` 只填真实发生的人工确认，未发生时明确写 `not performed`。

清单完成后先做原文证据核验，再进入绘制：

```bash
python3 "$SKILL_DIR/scripts/verify_provenance.py" \
  --manifest /app/work/entity_relationship_manifest.json \
  --source-root /input --out /app/output/provenance_report.json
```

该工具在真实 PDF/文本/CSV 中核对规范化后的原文引句，并检查声明的来源哈希、数据值和单位。mismatch 必须修正；扫描 PDF 或 OCR 无法逐字匹配时标 unresolved 并记录实际提取方式，不能把未核实项写成 high certainty。文本匹配只证明来源定位，不证明科学推理正确。证据与保真判定边界见 `SKILL_DIR/references/verification-and-evidence.md`。

### 3. 按工作单生成或编辑

**A. 新关系示意图**：可先用清单生成确定性布局初稿，减少坐标试错和重叠：

```bash
python3 "$SKILL_DIR/scripts/auto_layout.py" \
  --manifest /app/work/entity_relationship_manifest.json --out /app/work/diagram_spec.json
```

该工具按有向关系生成从左到右的层级，保留来源、生成关系图例并报告循环或未建模的包含关系。它只是布局初稿：Agent 必须结合来源修正分组、标注、相对比例和复杂连线，不能接受自动布局代替科学判断。字段规范见 `references/diagram-spec-schema.md`，然后运行：

```bash
python3 "$SKILL_DIR/scripts/render_diagram.py" --spec /app/work/diagram_spec.json --check
python3 "$SKILL_DIR/scripts/render_diagram.py" --spec /app/work/diagram_spec.json \
  --out /app/output --dpi 300
```

得到分层可编辑 `diagram.svg`、真实 `diagram.png`、`diagram.pdf` 和 `render_report.json`。默认 `--out` 若未生成 PNG/PDF 会以非零状态结束，报告 `status=partial` 和具体 `png_pdf_error`；只有显式 `--svg-only` 才允许仅交付 SVG，不能把该状态当作完整导出。修复全部 error；overlap、图例不一致等 warning 必须逐项处理或说明。规范也复制到 `/app/output`。

如果默认绘制因 Matplotlib 不可用而返回 `partial`，保留其 SVG，并检查 `environment/resources.yaml` 中是否有实际可用的 SVG 导出后端。若有，再运行：

```bash
python3 "$SKILL_DIR/scripts/export_svg.py" \
  --input /app/output/diagram/diagram.svg \
  --out /app/output/diagram/diagram --formats png pdf --dpi 300
```

只有 PNG/PDF 文件真实存在且已核对报告后，才能把相应格式标为完成。`--svg-only` 用于明确的 SVG-only 交付，不替代题目要求的 PNG/PDF。

**B. 保留源文件的 SVG 编辑**：保留原文件，输出到新路径。写 edits JSON，用稳定元素 ID 做文本替换、属性修改、移动、激活/抑制/结合关系及方向修改；每项编辑写 `source` 和 `reason`。详见 `SKILL_DIR/references/editing-and-result.md`。

```bash
python3 "$SKILL_DIR/scripts/edit_svg.py" --input ORIGINAL.svg --edits edits.json --check
python3 "$SKILL_DIR/scripts/edit_svg.py" --input ORIGINAL.svg --edits edits.json \
  --output /app/output/edited.svg
python3 "$SKILL_DIR/scripts/export_svg.py" --input /app/output/edited.svg \
  --out /app/output/edited --formats png pdf --dpi 300
python3 "$SKILL_DIR/scripts/verify_edit.py" --original ORIGINAL.svg \
  --edited /app/output/edited.svg --edits edits.json \
  --out /app/output/edit_preservation.json
```

该工具保留未修改的 XML 子树、ID、图层和元数据，但 XML 格式可能被规范化。`verify_edit.py` 独立比较原件与编辑件，拦截未授权 ID 的新增、删除和变更；只有移除目标子树及关系编辑器新增的 marker 属于允许变化。该报告是 source-preserving edit 的结构证据，仍需渲染检查。若原件不是可编辑 SVG，保留原件，记录转换方法与损失；只有无法编辑时才重绘，并明确标为重绘而非保留源文件编辑。

按材料合同或目标期刊指定格式导出；不要无目的地产生所有格式。`export_svg.py` 支持 `--formats png pdf eps tiff`：PNG/PDF 需要 CairoSVG、rsvg-convert 或 Inkscape；EPS 需要 Inkscape；TIFF 需要 Pillow 和真实 PNG 渲染后端。只记录实际成功生成的文件，并检查 `.export.json` 中的工具、尺寸与失败项。

**C. 来源数据图表**：从真实来源保留 CSV 副本和提取记录。`render_chart.py` 支持 scatter/line/bar、数值或类别横轴、多序列图例与可选误差列，不补值、不聚合：

```bash
python3 "$SKILL_DIR/scripts/render_chart.py" --csv ACTUAL.csv --x X_COLUMN --y Y_COLUMN \
  --series SERIES_COLUMN --kind line --title "SOURCE-SUPPORTED TITLE" \
  --xlabel "X (unit)" --ylabel "Y (unit)" --source "actual.pdf, Table 2" \
  --out /app/output/chart
```

省略不存在的 `--series` 或 `--error`。得到 SVG/PNG/PDF 与 `chart.mapping.json`；后者逐点记录 CSV 行号、原值、序列、颜色和标记。图例数量必须等于实际序列数量。

若 Matplotlib 不可用，先不要把绘图错误归类为缺失数据；按 `resources.yaml` 检查可用工具。只有在存在实际可用的替代绘制/导出链路时才继续，否则保留源 CSV、映射计划和 partial 结果，写明缺少的后端。不能用占位 SVG 或空白 PDF 伪装导出成功。

### 4. 检查真实导出件

必须打开实际 PNG 预览，检查：遮挡、裁切、文字溢出、误连、箭头/T 型端方向、分组边界、子图编号、图例、标注、单位和相对比例。仅查看 XML 或文件大小不能替代图面检查。

`export_svg.py` 用于已有/编辑后 SVG；没有 CairoSVG、rsvg-convert 或 Inkscape 时会诚实失败，不生成假文件。此时使用 `resources.yaml` 提供的实际渲染器，并在结果中记录。分辨率、字体、线宽、色彩和期刊尺寸检查见 `SKILL_DIR/references/export-checklist.md`。

### 5. 写结果并做最终验证

`result.json` 保留合同模板，填入真实存在的产物路径，并包含 `status`、`sources`、`uncertainty`、`change_log`。状态使用合同允许的取值；未规定时用 `success|partial|failed`。部分完成必须列明缺失项，失败必须说明原因。

```bash
python3 "$SKILL_DIR/scripts/validate_outputs.py" \
  --case /input/case.json --result /app/output/result.json \
  --output-dir /app/output --manifest /app/output/entity_relationship_manifest.json \
  --provenance /app/output/provenance_report.json
```

该工具检查合同字段、null 占位、文件存在性、SVG 可编辑结构、PNG/PDF/EPS/TIFF 文件签名、PDF 可选文本和可用时的字体嵌入，并要求 `provenance_report.json` 为 `ok=true`；它不替代科学判断。编辑任务额外传入 `--edit-preservation /app/output/edit_preservation.json`。修复 error，并保留 `validation_report.json`。warning 若无法消除，写入 uncertainty。最终结果还应包含 `provenance_report.json`；编辑任务包含 `edit_preservation.json`。合同字段仍为 null、必要证据未核验或源编辑存在未授权变化时，状态不得为 success。

源文件编辑记录必须逐项包含目标 ID、动作、来源、理由以及可观察到的 before/after 值；缺少来源或理由时 `edit_svg.py` 会拒绝整批编辑。交包前可运行 `python3 "$SKILL_DIR/scripts/validate_skill_package.py" "$SKILL_DIR"`，检查 UTF-8 文件数、大小、符号链接和必需 frontmatter。该检查不执行案例，也不证明图稿科学正确。

## 异常处理

- 材料缺失：列出缺失文件和受影响元素，状态为 partial/blocked（依合同），不补造。
- 来源矛盾：并列记录原文与位置，按任务指定优先级处理；无优先级时保留不确定性，不擅自消解。
- 证据核验不匹配：回到实际页码和原文修正引句或元素；不得通过降低校验标准、删来源或编造引句通过检查。
- 数据与图例不符：回到实际序列/分类重建图例，不能靠删数据或改标签掩盖。
- 字体或导出失败：保留 SVG，记录工具错误和未完成的格式，不把占位文件当成功。
- 预算不足：立即保存当前真实产物、清单、变更记录和 partial `result.json`，再继续改善。

## 最小调用示例（仅示意，非正式案例结果）

`SKILL_DIR/examples/example_spec.json`、`example_manifest.json`、
`example_edit_source.svg` 和 `example_chart_synthetic.csv` 都是合成接口示例。它们不是正式案例答案或科学证据。可按需分别演示来源核验、布局/渲染、源 SVG 编辑和数据图表：

```bash
python3 "$SKILL_DIR/scripts/verify_provenance.py" \
  --manifest "$SKILL_DIR/examples/example_manifest.json" \
  --source-root "$SKILL_DIR/examples" --out /app/work/example_provenance.json
python3 "$SKILL_DIR/scripts/auto_layout.py" \
  --manifest "$SKILL_DIR/examples/example_manifest.json" --out /app/work/example_layout.json
python3 "$SKILL_DIR/scripts/render_diagram.py" \
  --spec "$SKILL_DIR/examples/example_spec.json" --out /app/work/example
python3 "$SKILL_DIR/scripts/edit_svg.py" \
  --input "$SKILL_DIR/examples/example_edit_source.svg" \
  --edits "$SKILL_DIR/examples/example_edits.json" \
  --output /app/work/example-edited.svg
python3 "$SKILL_DIR/scripts/verify_edit.py" \
  --original "$SKILL_DIR/examples/example_edit_source.svg" \
  --edited /app/work/example-edited.svg \
  --edits "$SKILL_DIR/examples/example_edits.json" \
  --out /app/work/example-edit-preservation.json
python3 "$SKILL_DIR/scripts/render_chart.py" \
  --csv "$SKILL_DIR/examples/example_chart_synthetic.csv" \
  --x time_h --y signal_au --series condition --kind line \
  --title "Synthetic chart example" --xlabel "Time (h)" \
  --ylabel "Signal (a.u.)" --source "synthetic CSV, all rows" \
  --out /app/work/example-chart
```

示意输出包括 `diagram.svg`、可用时的 PNG/PDF、`render_report.json`、
`example-edit-preservation.json` 和 `chart.mapping.json`。示例不构成任何正式案例答案或科学结论。
