---
name: academic-ppt-template-adaptation
description: >
  当需要把真实论文、研究材料或现有 PPT 按指定学术模板生成、迁移或编辑为可编辑 PPTX，并交付逐页证据映射、
  讲稿/备注和真实 PDF/PNG 渲染检查时使用。覆盖 slide master/layout/placeholder 真实继承、固定页数与受众、
  论文主线、图表等比适配、字体字号一致性、批量模板适配和输出合同校验。不用于无来源内容扩写、科研结论编造、
  海报或艺术封面设计，也不以技术文件检查替代学术质量判断。
---

# 学术 PPT 模板与格式适配

目标是把真实论文/研究材料或现有 deck 组织成可讲述、可编辑、可逐页复核的学术汇报。核心不是页数或视觉效果，而是指定模板是否真实继承、页内主张与图表是否回到来源、整册导出是否一致。

## 不可妥协的规则

1. 所有研究问题、方法、结果、数值、图号、限制和结论均来自真实输入；不凭文件名、领域标签或常识补造。无法定位的内容标为 unresolved。
2. 真实模板套用必须形成可检查的 `slide → slideLayout → slideMaster` 关系。仅改配色或复制页面截图不算模板继承。
3. 固定受众、讲解时长和页数是硬约束。文本溢出时优先压缩表达、重排或按任务允许范围拆页；不得截断科学事实，不得把字号压到不可读。
4. 图表保持纵横比，坐标轴和图例必须可读；图号、标题和正文引用一致。不得以拉伸或静默裁切掩盖适配问题。
5. 技术校验通过不证明学术正确。每页都要保留来源，缺失、矛盾、转换损失和未渲染部分必须如实记录。

## 路径与预算

- `SKILL_DIR` 是本文件所在目录，脚本位于 `SKILL_DIR/scripts/`。先确认实际路径，不依赖当前工作目录。
- 原始输入通常为 `/input/case.json`、`/input/task.md`、论文、图表、目标模板和可能的 starting deck。草稿写入 `/app/work`，最终产物写入 `/app/output`。
- 预算为 64 次模型请求、900 秒、每次响应含推理最多 16384 token。前三分之一预算内保存当前 PPTX、证据表和 partial `result.json`，之后增量完善，不把全部写入留到最后。
- 若提供 `environment/resources.yaml`，先读取实际 Office/PDF/字体工具。记录真实工具版本；缺少工具时不声称渲染或检查已完成。

## 执行流程

### 1. 读合同、任务和材料

读取 `case.json`、`task.md`，原样记录 `case_id`、`output_contract`/`outputContract`、指定页数、受众、时长、模板路径、starting deck 和导出要求。`result.json` 不得改名或遗漏合同字段。

逐个读取真实材料：PDF 同时提取文字和渲染相关页面；图表核对原始图号、坐标、单位和来源；已有 PPTX 检查文字、备注、图像和页级结构。论文主线按“研究问题 → 方法 → 关键结果 → 限制 → 结论”整理，所有数值与单位照抄来源。

### 2. 检查真实模板结构

```bash
python3 "$SKILL_DIR/scripts/inspect_pptx.py" --input TARGET_TEMPLATE.pptx \
  --out /app/work/template_inspection.json
```

读取实际 layout 名称、placeholder 类型/idx/位置、主题字体和颜色。编辑 starting deck 时也检查其结构。不要猜测 `Title and Content` 一定存在；计划中使用报告中实际出现的 layout 名称或索引。

### 3. 选择正确模式并写页级计划

- `create`：从目标模板新建；模板示例页默认移除，母版和版式保留。
- `edit`：任务要求修改现有 deck 且保留原模板/对象时使用；以 starting deck 为基底，仅改计划列出的页面。
- `adapt`：把现有 deck 迁入目标模板时使用；以目标模板为基底，把来源页内容重排到目标版式，并记录 `source_slide`。这是内容重排，不声称字节级保留。

计划结构见 `SKILL_DIR/references/deck-plan-schema.md`。每页写一个可证明的页级主张，指定真实 layout、标题、正文、讲稿/备注、证据定位和图表。封面、方法、结果、限制、结论等页型按任务与材料完整覆盖；讲解顺序和备注服务于规定受众与时长。

### 4. 生成或编辑 PPTX

```bash
python3 "$SKILL_DIR/scripts/build_deck.py" --plan /app/work/deck_plan.json \
  --output /app/output/deck.pptx
```

工具使用模板的真实 slide layout 新增页面，保留主题继承；缺占位符时记录替代文本框，不伪装成已继承占位符。正文不会自动缩成小字，疑似溢出会写 warning。图片支持 `contain` 等比完整放入和 `cover` 居中裁切，逐图记录原生像素、目标框和裁切比例。

输出同时包含 `deck.evidence.json`：模板/source deck 哈希、每页来源、实际 layout/master 路径、讲稿、图表来源与变更记录。将页级证据表和计划复制到 `/app/output`，供独立复核。

### 5. 渲染并逐页检查

```bash
python3 "$SKILL_DIR/scripts/render_deck.py" --input /app/output/deck.pptx \
  --out /app/output/deck --dpi 120
```

得到真实 `deck.pdf` 和 `deck_slides/slide-*.png`。若本机没有 LibreOffice/soffice，使用平台 office-renderer；不得用空白 PNG 或旧图代替。逐页打开 PNG 检查：标题和正文溢出、占位符缺失、旧模板残留、字体替换、图片丢失/变形、图例可读性、页脚页码、跨页一致性。发现问题后修改计划或可编辑源文件并重新渲染，不能只修导出件。

### 6. 写结果并验证整册

`result.json` 先保留原合同模板，再填真实产物路径，并包含 `status`、`sources`、`uncertainty`、`change_log`。状态使用合同允许的取值；未规定时用 `success|partial|failed`。partial 必须列明缺失页、未导出格式或未验证项。

```bash
python3 "$SKILL_DIR/scripts/validate_deck.py" \
  --deck /app/output/deck.pptx --plan /app/work/deck_plan.json \
  --case /input/case.json --result /app/output/result.json \
  --output-dir /app/output --pdf /app/output/deck.pdf \
  --slides-dir /app/output/deck_slides
```

对 create/adapt，校验器逐页比较目标模板的 layout/master XML；同时检查页数、计划文字、备注、图片、合同字段、PDF 页数和 PNG 数。修复全部 error，保留 `validation_report.json`。warning 若未消除，写入 uncertainty；科学内容与视觉质量仍需人工/Agent 逐页复核。

## 异常处理

- 模板缺版式或占位符：选择实际存在的最近版式，记录替代及理由；不伪造占位符继承。
- 文本过多：回到来源压缩为更短的同义主张，不删数值/单位/限制；仍溢出则 partial，不强塞。
- 字体缺失：记录实际替换和受影响页面；优先沿用主题字体，使用运行时 font-discovery 检查，不假定 Arial/中文字体存在。
- 图表源失效：不换成无关图片；保留来源说明和占位状态，标 partial。
- Office 导出失败：保存 PPTX、证据表、错误日志和 partial result；PDF/PNG 未完成须明确写出。
- 预算不足：优先保证整册可编辑和真实 partial 状态，不留下“前三页完成、其余旧模板”却标 success 的结果。

## 最小调用示例（合成接口示例，非正式案例结果）

```bash
python3 "$SKILL_DIR/examples/make_synthetic_fixture.py" --out /app/work/ppt-example
cp "$SKILL_DIR/examples/example_plan.json" /app/work/ppt-example/plan.json
python3 "$SKILL_DIR/scripts/build_deck.py" --plan /app/work/ppt-example/plan.json \
  --output /app/work/ppt-example/example.pptx
```

示意输出为可编辑 `example.pptx` 与 `example.evidence.json`。示例由合成模板和合成图片生成，不代表正式案例内容、科学结论或平台成绩。
