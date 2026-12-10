# 渲染、逐页复核与结果记录

## 一、真实导出链

1. 保存可编辑 PPTX，并保留输入模板、starting deck 和图像的来源路径及 SHA-256。
2. 用 LibreOffice/soffice 或平台 office-renderer 导出 PDF。
3. 用 Poppler `pdftoppm` 把实际 PDF 转成逐页 PNG。
4. 比较 PPTX 页数、PDF 页数和 PNG 数量。
5. 打开每张 PNG 检查；不能只检查封面和前三页。

`render_deck.py` 默认 120 dpi 用于视觉检查。若任务要求投稿级位图，可提高到 300 dpi，但这不改变 PPTX/PDF 中矢量内容的本质。记录实际 Office 与 Poppler 工具版本。

## 二、逐页检查表

| 类别 | 检查项 |
|-|-|
| 内容 | 页级主张、数值、单位、图号、限定条件与来源一致 |
| 模板 | 每页使用预期 layout；无示例页、旧配色或旧页脚残留 |
| 文本 | 标题/正文不溢出、不重叠、不裁切，无不可读小字 |
| 图表 | 图片未丢失或拉伸，坐标轴、图例、误差线和图注可读 |
| 讲解 | 备注与当页内容一致，顺序适合指定受众和时长 |
| 一致性 | 标题位置、页码、页脚、字号层级、留白跨页一致 |
| 导出 | PDF 页数等于 PPTX；字体替换和图片缺失有记录 |

检查失败时修改可编辑源文件或计划，再重新导出。只在 PNG 上修补不能解决 PPTX 源文件问题。

## 三、result.json 与日志

保留 `/input/case.json` 的 `case_id` 和 `output_contract` 原始字段。产物路径优先相对 `/app/output`。至少记录：

- `status`：真实完成度，遵守合同状态枚举。
- `sources`：论文、图表、模板和 starting deck 的文件名、版本/哈希、页码或图号。
- `uncertainty`：未定位证据、字体替换、未渲染页面、转换损失和视觉检查限制。
- `change_log`：页级新增/修改/删除、来源页到目标页映射、占位符 fallback 和重排原因。
- 产物：PPTX、PDF、逐页 PNG、页级 evidence JSON、plan、build/render 日志和 validation report。

`validate_deck.py` 只检查结构、合同和可复核性，不判断科学质量，也不代替逐页视觉检查。缺少 PDF/PNG 时不能声称完整渲染链已验证，应以 partial 交付。
