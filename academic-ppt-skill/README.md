# Academic PPT template adaptation Skill

面向 Bohrium Playground `challenge-ppt-710fbc72`（学术 PPT 模板与格式适配）的可复用 Agent Skill。输入为真实论文/研究材料、目标 PPTX 模板和可选 starting deck；输出为可编辑 PPTX、逐页证据映射、讲稿/备注、真实 PDF/PNG 预览及验证记录。

## 核心能力

- **真实母版/版式继承**：新增页由指定 slide layout 创建，校验 slide → layout → master 关系及 XML 一致性。
- **三种工作模式**：从模板新建、保留 starting deck 的定向编辑、向目标模板重排现有内容。
- **页级证据与讲解**：每页保留论文/图表定位、备注和来源页映射。
- **图表适配**：contain 等比完整放置或 cover 有记录的居中裁切，禁止拉伸。
- **整册验证**：页数、计划文字、备注、图片、合同字段、PDF 页数和逐页 PNG 数。

工具不替代科学判断；技术校验通过不等于学术内容正确。

## 文件

```text
SKILL.md
scripts/inspect_pptx.py       # 标准库 OOXML 模板/继承检查
scripts/build_deck.py         # 模板版式驱动的 PPTX 新建、编辑和适配
scripts/render_deck.py        # LibreOffice + Poppler 真实 PDF/逐页 PNG
scripts/validate_deck.py      # 继承、内容、导出和 output_contract 校验
references/                  # 计划 schema、版式规则、渲染复核规范
examples/                    # 合成模板生成器和接口示例
```

## 依赖与版本

- Python 3.10+。
- `inspect_pptx.py` 仅需标准库。
- `build_deck.py` 需要 `python-pptx>=1.0,<2` 和 Pillow；本工作副本以 Python 3.12、python-pptx 1.0.2、Pillow 13.0.0 做了合成测试。
- `render_deck.py` 需要 LibreOffice/soffice 和 Poppler `pdftoppm`。若运行时没有，使用平台 office-renderer；缺失时返回非零并如实记录，不伪造 PDF/PNG。

安装 Python 依赖：

```bash
python3 -m pip install -r requirements.txt
```

## 最小示例（合成数据，非正式案例结果）

```bash
python3 examples/make_synthetic_fixture.py --out /tmp/ppt-skill-example
cp examples/example_plan.json /tmp/ppt-skill-example/plan.json
python3 scripts/build_deck.py --plan /tmp/ppt-skill-example/plan.json \
  --output /tmp/ppt-skill-example/example.pptx
python3 scripts/inspect_pptx.py --input /tmp/ppt-skill-example/example.pptx \
  --out /tmp/ppt-skill-example/inspection.json
```

示意输出为 `example.pptx`、`example.evidence.json` 和 `inspection.json`。正式运行时，页级计划必须从实际论文、模板和 starting deck 生成，不得把示例当作答案。
