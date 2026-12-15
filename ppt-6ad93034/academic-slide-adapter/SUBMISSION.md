# 学术 PPT 生成与编辑：证据绑定、模板继承与逐页版本复核

## 好任务

本作品面向论文汇报、组会、开题、中期、答辩和项目评审中的学术演示稿生成与局部编辑。它处理的不是单纯排版，而是材料转换中容易断裂的复核链：研究主线在页序重排后仍应成立；数字、单位、图号、图注和结果归属应能回到原文；模板母版与占位符应真实继承；修改一页不应无声改动其他对象；交付版本应对应同一批 PPTX、PDF、PNG、备注和检查记录。

现有流程常见的问题包括整段搬运论文、按印象取整、以示意图替代实验结果、旧模板对象残留、导出后文字或图像裁切，以及多轮修改后无法定位变化或回退。本作品将“实际 workorder—页级主张—证据定位—可编辑 PPTX—真实导出—逐页 diff—科学与视觉复核—结构化结果”固化为可复跑流程。

适用边界如下：不负责无来源的结论生成、文献综述、独立科研绘图、统计方法选择或论文语言润色；不重绘无法从原图或数据恢复的数据；不以结构检查替代科学审查，也不以合成测试替代正式案例效果。

## 好作品

### 输入、输出与调用条件

Harbor 中技能目录为 `/skills/weekly-skill`。运行时读取实际 `/input/case.json`、`/input/material.json`、`/input/artifacts/slide-workorder.json`、任务说明及原始科研材料，并检查组织方提供的 `target-template.pptx` 和/或 `starting-deck.pptx`。workorder 决定模式、总页数、受众、语言、时长、源文件保护、模板/起始稿和导出格式；case 决定 `case_id` 与原始 `output_contract`；科研材料决定页面事实。冲突不得静默覆盖。

工作文件写入 `/app/work`，最终文件写入 `/app/output`，包括：

- `presentation.pptx`：真实 layout/master 关系、可编辑文本与图片、逐页讲稿和证据备注；
- `rendered/presentation.pdf` 与逐页 PNG：仅由真实 LibreOffice/Poppler 转换产生；
- 页级计划、来源哈希、构建/渲染/审计/复核报告；
- `version-diff.json`：前后版本逐页标题、版式、备注及对象级变化；
- `result.json`：保留原合同字段，并填写 `editable_source`、`export_artifact`、`content_map`、`compliance_checks`、`exceptions`。

Python 依赖为 `python-pptx` 与 Pillow；本次开发实测版本为 Python 3.12.14、`python-pptx` 1.0.2、Pillow 13.0.0。运行环境允许安装时，可使用其授权的包管理机制，例如 `python -m pip install --user python-pptx Pillow`。PDF 提取使用 Poppler，本机实测 `pdftotext`/`pdftoppm` 25.01.0。真实演示稿导出另需 LibreOffice 兼容的 `soffice`；`pdfinfo` 和 `fc-list` 用于可用时的页数与字体记录。缺失依赖会进入结构化错误和异常清单，不能写成导出成功。

### 关键流程

1. 在详细解析前创建不可覆盖的早期 `result.json`；清点 case、material 和 workorder 的显式字段、路径候选、重复歧义及实际文件哈希。
2. 提取论文全文和逐页文本，生成真实 PDF 页面 PNG；图表裁切保留来源、像素坐标、输入输出哈希和未重采样记录。
3. 检查实际母版、版式、占位符、主题和起始稿对象。create 模式在目标模板中重建页面；adapt 模式按原页顺序一对一编辑，只允许按名称或 ID 删除计划明确指定的对象。
4. 编写页级计划。每页包含叙事角色、单一主张、时间预算、非重复讲稿、证据类型、结果归属和精确定位；插入图的来源与定位必须匹配本页证据。
5. 构建 PPTX 并重开验证标题、备注、版式和关系。每次重建前归档当前 deck、计划、渲染与复核记录，保留可回退版本。
6. 对实际保存的 deck 执行 LibreOffice→PDF→PNG 转换，核对 deck/PDF/PNG 哈希和页数；总览图只用于整册检查，逐页结论必须来自全尺寸 PNG。
7. 运行结构审计和版本 diff。diff 同时按 shape ID 与对象身份匹配，避免把“删除旧对象后复用 ID 新增对象”误记为原对象修改。
8. Agent 分别执行科学、视觉和讲稿复核，记录数值单位、图表身份、归属、论断强度、限制、溢出、可读性、模板一致性和转场。deck 改变后，旧复核自动失效。
9. 最终化脚本绑定实际产物，保留不确定性和修改记录，并校验原合同。只有 workorder 清点、构建、真实渲染、结构审计、匹配 diff、逐页复核和原合同均通过时才为 `complete`；失败或缺失阶段写入 `exceptions`，以 `--allow-partial` 保存当前部分结果。

完整字段与命令见 `SKILL.md` 和 `references/contracts.md`，科学与视觉方法见 `references/method.md`，最小合成调用见 `references/example.md`。`assets/` 中所有案例、计划、workorder 和输出均明确标为未执行接口示例，不是正式答案。

### 可复用资源与自查

- `inspect_workorder.py`、`extract_pdf.py`、`crop_image.py`：实际输入约束、页级文本/图像与变换来源记录。
- `inspect_template.py`、`build_deck.py`：真实模板清单、创建/适配、占位符回退、输入保护和定向对象编辑。
- `render_deck.py`、`make_contact_sheet.py`：真实导出、逐页 PNG 和整册总览。
- `audit_deck.py`、`diff_decks.py`、`review_deck.py`：结构/产物审计、逐页版本差异和复核记录。
- `init_result.py`、`finalize_result.py`：早期状态、合同保持、根级字段映射、异常记录与部分结果保存。
- `self_test.py`：临时合成 fixture 的可复跑回归测试；`check_submission.py`：文本资源、UTF-8、数量/大小、符号链接、必需文档和常见凭证模式检查。

本地回归命令：

```bash
python scripts/self_test.py
python scripts/check_submission.py --root . --require-github
```

涉及版面构建的维护修改仍应在具有 LibreOffice 的环境中重跑真实全链路，并对每一页最新 PNG 进行人工或 Agent 视觉检查。不同论文和模板的科学质量不能由脚本版本号或结构检查推定。

## 好效果

本次工作副本实际执行了 11 项合成回归测试，全部通过。测试覆盖：workorder 约束与文件清点；早期合同字段及字符串/数组/对象类型保持；真实 create/adapt PPTX 构建；输入文件哈希不变；无标题占位符时的可编辑回退；定向删除及新增对象 diff；页数、总时长和图像—证据错位拒绝；缺失渲染器时保存 `partial`；最终化完整/缺报告分支；未变化 deck 的零对象差异。其中包括一项真实 Poppler 测试，完成两页 PDF 的全文/逐页文本与 PNG 提取，并完成 280×200 像素的无重采样裁切及来源记录。

本机没有 LibreOffice，因此本次未声称 PPTX→PDF/PNG 的真实转换通过。最终化成功分支使用临时、明确标注的 synthetic test double，仅证明哈希关联、状态传播、根级字段和原合同校验逻辑；PDF/PNG 及复核通过值不构成真实渲染、科学审查或视觉质量证据。正式运行时仍必须由真实渲染器和最新逐页检查取代这些测试替身。

本版本尚未在组织方三个固定案例上取得新的正式评分，也未进行基础 Agent 对照，因此不声称相对基础 Agent 或历史版本的质量、效率增益。公平比较应使用相同论文、模板、软件、页数和评价标准，分别记录总耗时、返工页数、失败检查、科学偏差与视觉偏差；平台重复固定案例测评仍是正式效果和增益的依据。
