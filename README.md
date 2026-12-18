# mc_mcp V1

让支持 MCP 的 AI 助手直接在 Minecraft Java 版里搭建建筑。你用自然语言描述需求，助手负责打开世界、读取地形、放置方块、检查结果和保存退出。

每个项目都有独立的单人创造存档。新世界采用超平坦纯虚空，关闭天气变化和生物自然生成。再次使用同一个项目名，就能接着上次的进度施工。

[下载完整项目 ZIP](https://github.com/XenonRuler/mc_mcp-V1/archive/refs/heads/main.zip) · [查看模组源码](fabric/) · [JAR 校验值](SHA256SUMS)

## 安装

当前支持 **Windows x64 + HMCL**，需要 Python 3.12、Java 21 或更高版本，以及支持 stdio 的 MCP 客户端。

1. 在 [HMCL](https://github.com/HMCL-dev/HMCL) 中准备 Minecraft Java **1.21.11**、Fabric Loader **0.19.1** 和 [Fabric API 0.141.3+1.21.11](https://modrinth.com/mod/fabric-api/version/0.141.3%2B1.21.11)。正常启动一次后退出。
2. 下载并解压完整项目。在含有 `mc_mcp.py` 的目录打开 PowerShell，运行 `python .\configure.py`。按提示填入 `.minecraft` 的完整路径、`versions` 下的实例文件夹名，以及包含 `bin\javaw.exe` 的 Java 主目录。看到 `OK` 即配置成功。
3. 将服务注册到 AI 客户端。以 Codex CLI 为例，在同一目录运行以下命令。

```powershell
$python = (python -c "import sys; print(sys.executable)")
$server = (Resolve-Path .\mc_mcp.py).Path
codex mcp add mc_mcp -- $python -I -B $server
```

其他 MCP 客户端选择 `stdio`，命令填 Python 解释器的绝对路径，参数依次填 `-I`、`-B` 和 `mc_mcp.py` 的绝对路径。

> **无需把 JAR 放进日常游戏的 `mods` 目录。** 项目已包含编译好的模组。首次开工时，启动器会自动准备独立客户端，只加载 Fabric API 和 mc_mcp。

## 怎么用

在已加载 `mc_mcp` 工具的 AI 对话中直接描述任务。例如：

> 使用 mc_mcp 打开 SkyCity_V1。在出生点前方设计一座 15 格宽的石桥。先告诉我施工范围、材料和会覆盖多少方块，等我确认后再建。

确认方案后，继续说：

> 按方案建造，完成后检查每个方块，记下操作 ID，保存并退出。

下次想修改时，使用相同的项目名：

> 使用 mc_mcp 继续 SkyCity_V1。先查施工历史，找到上次建桥的记录，告诉我能否单独撤销。

## AI 能做什么

| 能力 | 对应工具 |
| --- | --- |
| 自动创建或重开项目，检查当前世界，保存退出 | `mc_open_project` · `mc_status` · `mc_close_project` |
| 移动专用角色加载远处区块，读取地形和方块 | `mc_focus` · `mc_terrain` · `mc_inspect` |
| 预览材料与覆盖范围，分批建造，逐格核验 | `mc_preview` · `mc_apply` · `mc_verify` |
| 查询施工记录，跨重启按批次撤销，跳过已被改成其他状态的位置 | `mc_history` · `mc_undo` |

单批最多 65,536 格，大型建筑可分批完成。当前仅支持专用单人主世界，适合静态建筑，不支持多人服务器、方块实体或自定义 NBT。

**存档位置**　世界保存在 `instance/saves/<项目名>/`，项目登记和撤销记录位于 `runtime/`。结束施工后可以把整个世界文件夹复制到日常实例的 `saves` 中参观。请保留原施工目录并定期备份，移动存档可能导致旧撤销记录无法匹配。
