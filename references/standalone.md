# 独立 IntLib 的编译与字段修改

## 编译 LibPkg

`compile_standalone.py` 适用于项目内用相对路径引用的 `.SchLib`、`.PcbLib`。原文件和正式 `edu_ad.IntLib` 保持原样。把用户指定的目录和文件名传入入口。

```powershell
python -B -X utf8 "$env:USERPROFILE\.codex\skills\ad-intlib-merge\scripts\compile_standalone.py" 'C:\路径\器件.LibPkg' 'C:\目标目录\器件.IntLib'
```

目标已有同名文件且用户要求更新时，追加 `--replace`。入口会先在临时工程调用 `Project.DM_Compile`，再调用 `CreateIntegratedLibrary(Project, 完整的IntLib输出路径, False)`。直接调用后者可能会产生有文件、无器件的空库。入口检查器件索引、封装关联和内嵌源库数据后才发布，并打印 Design Item ID、Comment、Description 和 Footprint。若命令行脚本没有完成，检查 Altium 的 Messages 面板，并可对临时副本用 **Project → Compile Integrated Library**。临时副本编译后再检查输出和移动成品。

## 修改已有 IntLib 的器件字段

1. 优先使用成品对应的源库。若只有成品，先复制到临时目录，在 Altium 打开该副本并选 **Extract**，取得对应 `.LibPkg`、`.SchLib`、`.PcbLib`。
2. 打开工作副本的 `.SchLib`，在 **SCH Library** 面板双击对应器件，打开 **Properties**。按用户要求逐项修改，下表中的三个字段分别保存。
3. 保存 `.SchLib`，用临时工程重新编译。核对成品打印的字段和原有 Footprint。只改符号字段时，核对成品内嵌的 `.PcbLib` 与修改前一致。临时工程能编译通过和实际成品内容匹配后，再替换用户指定的独立库。

| 字段 | 在 Altium 中的含义 |
| --- | --- |
| Design Item ID | 器件在库中的检索名称。例如把默认的 `Component_1` 改为型号。 |
| Comment | 器件的评注参数，可用于原理图上的标注。按用户要求单独设值。 |
| Description | 器件说明，显示在 Components 面板的 Description 列。源 SchLib 的描述为空时，该列也为空。按用户给出的描述或已核对的资料填写。 |

Altium Designer 的对应操作见[原理图库](https://www.altium.com/documentation/altium-designer/components-libraries/file-based-libraries/schematic)和[集成库](https://www.altium.com/documentation/altium-designer/components-libraries/file-based-libraries/integrated)。
