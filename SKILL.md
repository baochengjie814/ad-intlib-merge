---
name: ad-intlib-merge
description: 在 Windows x64 上用 Altium Designer 合并或重编集成库。用户说“合成新器件”时，将桌面 edu_ad 的转换器件增量合入 edu_ad.IntLib，自动为有主体外框的原理图符号填充浅黄色、尝试修复缺失的内嵌 3D 并归档。也用于将 LibPkg、SchLib、PcbLib 编译成指定位置的独立 IntLib，或修改独立库的器件名、Comment 和 Description。
---

# Altium Designer 集成库

- 合入正式 `edu_ad.IntLib` 并归档转换文件时，使用下面的增量入口。
- 用户指定单独的 `.IntLib` 或只修改独立库字段时，按[独立集成库流程](references/standalone.md)操作。

## 换机与依赖

首次安装见 [README.md](README.md#换机安装)。使用 Python 3.11 x64 运行 `scripts/setup_runtime.py` 安装依赖，已有环境用 `--check` 自检。换机时单独恢复用户的 `edu_ad`，不要把生产库、器件文件或工程提交到公开仓库。AD 安装位置不同时，合库用 `--ad`，独立编译用 `--exe`。

## 增量更新 edu_ad 集成库

在 PowerShell 运行本技能的增量入口。

```powershell
python -B -X utf8 "$env:USERPROFILE\.codex\skills\ad-intlib-merge\scripts\merge.py"
```

默认读取桌面 `edu_ad\转换文件`，从 `edu_ad\合成库\edu_ad.IntLib` 增量更新。用户点名部分器件时，用一个或多个 `--only '物料编号_完整型号'` 缩小批次。用户指定别的同结构目录时用 `--root`。缺少配对封装或原理图库的器件留在输入目录。用户要求替换已有同名器件时，需另行处理更新语义。

合成时 `scripts/symbol_fill.py` 在暂存的单器件 SchLib 中检查包围引脚根部的主体外框，使用浅黄色实心填充（`#FFFFB0`，AD 色值 `11599871`），保留外框线色、引脚和内部图形。无主体外框的分立符号保持原样。原始转换文件按原流程归档。按入口实际输出简报本批填充的器件。

遇到同名 `_cleaned.step` 存在但 PcbLib 未嵌入模型时，入口自动调用 `scripts/repair_3d.py`，无需另行确认。只在暂存副本上操作，归档保留原始转换文件。已内嵌模型的封装沿用原流程。

自动修复先核对转换报告、型号和文件哈希，比较 STEP 底部接触面与焊盘在四个直角方向的覆盖情况。当前适用于带明显大焊盘的顶层矩形贴片封装，要求原始 XY 和方向唯一吻合。按模型实际最低点补偿 Z，嵌入后用 AD 26 重存并回读焊盘、模型关联、定位及 STEP 字节。遇到不匹配或方向不明，保留该器件在转换目录并报告原因，继续合成其余合格器件。不要自行降级成二维入库或套用其他器件的补偿量。

脚本沿用原有库索引，按需通过 AD 26 命令行脚本重存新封装，再释放、替换、重载正式库。AD 可保持打开，重存时可能切换活动标签页。走线或放置过程中若用户指定稍后操作，等其指示。日常验收使用文件级检查，3D 预览和板上检查由用户自行完成。简报中区分自动修复、已内嵌和未合入的器件，列出修复的 Z 补偿和高度。

成功后源文件移入 `合成库\已合成转化文件`，保留 `originals` 层级。按输出简报型号、器件总数和归档结果。若发布或归档中断，再次执行入口会从已记录的批次继续；现有文件与记录冲突时，先核对差异。

默认运行环境为 Python 3.11 和 `D:\AD26\X2.EXE`。固定 Python 库位于 `%LOCALAPPDATA%\Codex\ad-intlib-merge\runtime-2026.6.9`。其中使用 altium-monkey 2026.6.9 和来自上游提交 `da6f072e4c92589f9e803525fb05b81b466c94e8` 的集成库编解码模块，日常运行可离线完成。
