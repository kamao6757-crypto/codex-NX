# Codex NX 插件

本仓库的默认插件使用 [NX Skill 1.1.1](nx-skill/README.md)，通过 NXOpen 驱动 Siemens NX / Designcenter。完整克隆包含 Python 模块、Codex 技能、中文数控指南、示例配方和测试。批处理和 MCP 核心只需 Python 3.9 或更高版本。实际生成刀路需要本机 NX 和对应 CAM 许可。

[下载安装包与校验值](https://github.com/kamao6757-crypto/designcenter-local-copilot/releases/tag/nx-skill-cnc-v1.1.1) · [新版技能](skills/nx/SKILL.md) · [中文数控指南](nx-skill/docs/cam-multi-axis.md) · [加工配方](nx-skill/examples/cam/)

## 1.1.1 更新

本次修复了 MCP 与 NX 批处理共用标准输入时可能出现的卡顿。如果客户端没有传入 SPLM_LICENSE_SERVER，启动器会读取 Windows 中已有的 NX 许可设置。

MCP 提供 29 个工具，其中 5 个用于数控编程。支持数控车、三轴铣削、3+1 和 3+2 分度定位、四轴联动及五轴联动。可以从工件和毛坯实体创建设置，也可以重算已有 Manufacturing 工序。五轴示例在本机安装的 SIM08 样件上复用驱动几何。

| 工具 | 用途 |
| --- | --- |
| `nx_cam_inventory` | 查看本机模板、机床库和后处理登记项 |
| `nx_cam_inspect` | 读取工件、刀具、几何组和程序顺序 |
| `nx_cam_program` | 按配方生成刀路并另存新零件 |
| `nx_cam_verify` | 重开保存件，读取切削段、刀轴变化和工艺参数，可选过切及刀柄检查 |
| `nx_cam_post` | 按程序顺序使用选定的后处理器导出待审 NC |

联动检查依据切削中的实际刀轴变化。机床运动可达性、夹具干涉和整机 NC 仿真需要按实际设备另行核验。工具不会下发程序到机床。

## 从仓库根目录运行

用 PowerShell 先完成离线验证。脚本按照根目录的 [.mcp.json](.mcp.json) 启动服务，核对版本、工具清单和五轴联动路由。此步骤不会打开 NX。

```powershell
python scripts\verify_nx_skill.py
```

从命令行检查安装或准备配方时，使用随仓库提供的源代码。

```powershell
$env:PYTHONPATH = (Resolve-Path .\nx-skill\src).Path
python -m nx_skill plan "四轴联动加工"
python -m nx_skill cam inventory
```

在支持本地 Codex 插件的宿主中选择仓库根目录。根插件清单将技能定位到 `skills/nx/SKILL.md`。MCP 注册名为 `nx`，以 `nx-skill` 子目录为工作目录运行 `python -m nx_skill.mcp`。若客户端需要手动配置，请把 `cwd` 改为该子目录的绝对路径，并保留 `PYTHONPATH=src`。只注册一份 `nx` 服务。实际加工文件放在 `NX_SKILL_WORKSPACE` 指定的工作区。

已有 NX 实时桥的用户可先查看 [新版安装和实时桥构建步骤](nx-skill/README.md#install)。使用实时桥前按本机 NX 版本编译。批处理数控接口可独立运行。

## NX 2512 兼容入口

原来的 [NX 2512 指南](legacy/nx2512/README.md)、[技能说明](legacy/nx2512/skill-2512.md) 和 [MCP 配置](legacy/nx2512/mcp.json) 已归档，原版 `scripts/start_mcp.ps1` 与 `nx_runtime` 目录仍可使用。兼容配置中的相对路径以仓库根目录为准。需要旧版时在独立客户端配置中选用该入口。旧版实时桥与新版桥分别管理。

## 维护和复核

`nx-skill/` 来自[主项目](https://github.com/kamao6757-crypto/designcenter-local-copilot/tree/main/nx-skill)发布的完整 ZIP。根技能和插件入口由 [同步脚本](scripts/sync_nx_skill.py) 生成。执行 `python scripts\sync_nx_skill.py` 可检查同步状态。更新时先移出已有 `nx-skill/`，使用发布 ZIP 和配套 `SHA256.txt` 中的 ZIP 摘要导入，再运行离线验证。

```powershell
python scripts\sync_nx_skill.py $zipPath --sha256 $zipSha256
python scripts\verify_nx_skill.py
```
