# ad-intlib-merge · Altium Designer 集成库合成助手

把嘉立创转换工具导出的 `.SchLib` 和 `.PcbLib` 增量合入已有的 `edu_ad.IntLib`。安装到 Codex 后，可以直接说 **合成新器件**，也可以单独使用 PowerShell 命令。

[下载 ZIP](https://github.com/baochengjie814/ad-intlib-merge/archive/refs/heads/main.zip) · [换机安装](#换机安装) · [日常使用](#日常使用) · [常见问题](#常见问题)

> **换机前请单独备份整个 `edu_ad` 文件夹。** 本仓库保存技能、脚本和安装说明。你的器件库、电子设计工程、STEP 模型、转换器和 Altium Designer 软件都保留在本地。只下载这个仓库无法恢复原有器件。

## 能做什么

| 任务 | 处理方式 |
| --- | --- |
| 增量合库 | 按完整文件名配对原理图和封装，跳过缺件或库内已有的同名器件，保留原有条目。 |
| 原理图底色 | 对可识别的单器件主体外框填充浅黄色 `#FFFFB0`，将底色置于引脚和内部图形后面。无外框的 MOS 管、按键等保留原样。 |
| 3D 模型 | 保留内嵌模型。缺少索引时调用 AD 重存。存在匹配的清理版 STEP 时尝试校验并修复缺失的模型。 |
| 发布与归档 | 校验候选库，向 AD 发送卸载和重载命令，替换正式库，归档已合入的源文件。记录批次状态以便中断后继续。 |
| 独立编译 | 通过 AD 将另一份自包含的 `.LibPkg` 编译为独立 `.IntLib`，无需合入日常库。 |

## 换机安装

### 1. 准备环境

- Windows x64、Python 3.11 x64（含 pip 和 `py` 启动器）、可运行的 Altium Designer。已使用 AD 26 测试。
- 使用 Git 克隆需要 Git for Windows。只下载 ZIP 时可免装 Git。
- 首次安装需要访问 PyPI、Python 文件下载站和 GitHub 的原始文件服务。安装完成后，日常合库使用本地依赖。

### 2. 安装到 Codex 技能目录

在 PowerShell 中执行。已有同名目录时请先看下方的更新说明，避免覆盖本地修改。

```powershell
$skill = Join-Path $HOME ".codex\skills\ad-intlib-merge"
git clone https://github.com/baochengjie814/ad-intlib-merge.git "$skill"
py -3.11 -B -X utf8 "$skill\scripts\setup_runtime.py"
py -3.11 -B -X utf8 "$skill\scripts\setup_runtime.py" --check
```

使用 ZIP 时，把解压得到的 `ad-intlib-merge-main` 文件夹改名为 `ad-intlib-merge`，放入 `%USERPROFILE%\.codex\skills\`。确认打开后直接看到 `SKILL.md`，再执行上面的第一行和最后两行。

安装程序将固定版本依赖放入 `%LOCALAPPDATA%\Codex\ad-intlib-merge\runtime-2026.6.9`，不会修改 AD 安装目录。已有同名运行环境时只检查，不覆盖。自检会校验补充模块并加载两个命令入口，不会启动合库或写入设计文件。

### 3. 恢复器件数据

将旧电脑上的 `edu_ad` 复制到新电脑的用户桌面，目录如下。若桌面由 OneDrive 接管，可用 `--root` 明确指定路径。

```text
edu_ad/
├─ 转换文件/
│  ├─ originals/
│  ├─ C123456_EXAMPLE.SchLib
│  ├─ C123456_EXAMPLE.PcbLib
│  ├─ C123456_EXAMPLE_cleaned.step
│  ├─ C123456_EXAMPLE_cleaned.json
│  └─ C123456_EXAMPLE_libraries.json
└─ 合成库/
   ├─ edu_ad.IntLib
   └─ 已合成转化文件/
```

示例型号仅用于说明命名。增量入口要求已有兼容的基础库，采用每个器件关联一个同名封装的结构。请勿创建空白文件充当基础库。若只有独立 `.LibPkg`，可先使用独立编译入口。

### 4. 确认 AD 路径

默认执行文件是 `D:\AD26\X2.EXE`。如位置不同，请在请求中注明实际路径，或者参考下方命令。首次使用建议保留一份库备份，并确认 AD 能正常打开。重新启动 Codex 或新建会话，让它发现技能。

## 日常使用

先将转换结果放进 `转换文件`，确保文件写入完成。不要在 AD 正执行其他脚本或正在交互布线时启动合库。AD 重存封装时可能切换当前标签页。

**通过 Codex**

- `合成新器件`
- `只合成 C123456_EXAMPLE，其他器件留在转换文件夹`
- `合成新器件，库目录在 E:\Libraries\edu_ad，AD 在 E:\Altium\X2.EXE`

**通过 PowerShell**

以下命令按需任选一条。执行合库会修改指定的正式库并移动已处理的源文件。

```powershell
$skill = Join-Path $HOME ".codex\skills\ad-intlib-merge"
py -3.11 -B -X utf8 "$skill\scripts\merge.py"
py -3.11 -B -X utf8 "$skill\scripts\merge.py" --only "C123456_EXAMPLE"
py -3.11 -B -X utf8 "$skill\scripts\merge.py" --root "E:\Libraries\edu_ad" --ad "E:\Altium\X2.EXE"
```

**独立编译**

```powershell
py -3.11 -B -X utf8 "$skill\scripts\compile_standalone.py" "E:\Lib\Example.LibPkg" "E:\Lib\Example.IntLib" --exe "E:\Altium\X2.EXE"
```

项目内的库文件需要使用相对路径，目标目录应已存在。确认希望覆盖已有输出时才使用 `--replace`。详见[独立库流程](references/standalone.md)。

## 核对结果

1. 查看命令输出和 `合成库\合成流程与3D问题记录.md`（若存在）。在 AD 的 Components 面板中搜索新增料号，核对引脚和封装名称。
2. 浅黄色填充与模型修复在暂存副本上完成。归档里保留转换器原始文件，已放到现有工程里的符号也不会自动改变。
3. 3D 自动修复仅处理适合判断方向的顶层矩形贴片焊盘。需匹配 `_cleaned.step`、`_cleaned.json` 和 `_libraries.json`，校验型号、文件哈希、底面覆盖和旋转唯一性。修复后回读焊盘、模型和高度。几何不匹配的器件留待检查。
4. 无内嵌模型且无匹配的清理版 STEP 时，合库成功也不代表具备 3D。投板前请在 AD 中核对方向、引脚编号、定位孔和实物尺寸。

## 更新技能

Git 克隆安装后可在 PowerShell 中执行以下命令，先检查本地修改，再快进更新。ZIP 安装请重新下载并备份旧目录。

```powershell
$skill = Join-Path $HOME ".codex\skills\ad-intlib-merge"
git -C "$skill" status --short
git -C "$skill" pull --ff-only
py -3.11 -B -X utf8 "$skill\scripts\setup_runtime.py" --check
```

下载和运行本技能不会自动上传任何文件。维护者的同步任务与仓库分开配置，其他电脑克隆后不会继承。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 找不到 Python 或导入失败 | 用 `py -3.11 -V` 确认解释器，再运行安装脚本。安装不完整时，先备份并重命名对应的运行环境目录，然后重新安装。 |
| AD 提示另一个脚本正在执行 | 等待前一个任务退出，处理脚本调试器断点和模态对话框。不要并发启动多个合库任务。 |
| 文件仍留在输入目录 | 检查同名器件、缺失配对文件、归档重名和 3D 校验提示。个别转换器输出的 `_model.*` 附件需单独核对归档。 |
| 发布或归档中断 | 保留源文件、临时目录和 `%LOCALAPPDATA%\Codex\ad-intlib-merge\jobs`。对相同根目录重新执行，优先恢复未完成批次。发生哈希冲突时先核查文件差异。 |
| 换机后只看到技能，看不到器件 | 从私人备份恢复 `edu_ad`，在 AD 中加载 `合成库\edu_ad.IntLib`。 |

## 代码与依赖

技能入口见 [SKILL.md](SKILL.md)。[合库脚本](scripts/merge.py) 调用[库索引处理](scripts/catalog.py)、[符号填充](scripts/symbol_fill.py)和 [3D 修复](scripts/repair_3d.py)。另有[独立编译](scripts/compile_standalone.py)和[环境安装](scripts/setup_runtime.py)。

Python 依赖版本见 [requirements.txt](requirements.txt)。安装器使用 [Altium Monkey 固定提交](https://github.com/wavenumber-eng/altium_monkey/tree/da6f072e4c92589f9e803525fb05b81b466c94e8/src/py/altium_monkey) 中的五个模块，逐个验证 SHA-256，将其中的 `altium_intlib.py` 以 `edu_intlib.py` 加载。第三方软件及依赖各自适用其原有许可。
