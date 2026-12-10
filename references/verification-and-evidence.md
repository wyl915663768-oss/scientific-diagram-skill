# 证据、编辑保真与最终状态

## 证据核验

`verify_provenance.py` 对 manifest 中每个实体、关系和数据项检查：

1. `source.ref` 是否对应实际文件；
2. 声明的 SHA-256 是否等于实际文件哈希；
3. `source.quote` 经 Unicode/空白规范化后是否出现在真实提取文本中；
4. 数据项的原始值和单位是否出现在所引原文中。

PDF 提取使用真实 `pdftotext`；扫描件或 OCR 文本无法逐字匹配时，标记 unresolved，并记录 OCR/渲染工具和页面。不能把未提取到文本当作引句正确。核验通过只说明引文存在，关系方向和科学含义仍需回看原文语境。

## 编辑保真

`edit_svg.py` 的变更日志记录目标、来源、理由和 before/after。`verify_edit.py` 再独立检查：

- 删除的 ID 只能属于显式 remove 目标子树；
- 变化的 ID 只能是目标或其祖先；
- 新增 ID 只能是关系编辑器生成的 marker；
- 重复 ID、目标缺失和未授权变化均失败。

该验证关注 ID 可寻址元素的结构保真。文本改后仍可能溢出，箭头仍可能遮挡，因此必须查看真实渲染件。

## 合同与状态

`scaffold_case.py` 在开始时保留所有合同字段并建立 partial result。字段为 null 表示未完成，不是可交付值。最终 success 的必要条件包括：

- 原合同字段全部有实际值；
- 声明的文件存在，最终结构校验无 error；
- 必需来源引句已核验，未核实内容明确标为 unresolved；
- 编辑任务通过非目标元素保真检查；
- 实际 PNG/PDF 已生成并逐项目视检查；
- sources、uncertainty、change_log 与真实执行一致。

任何条件不满足时，保留可用产物并用 partial/failed 说明具体缺口，不为追求表面完整而改状态。
