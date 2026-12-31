# NX Skill 1.1.1 更新与安装

本版在 NX Skill 和 MCP 中增加数控编程入口。已使用本机 Designcenter 2606 验证。使用其他版本时，先检查安装资源、模板和 CAM 许可。

## 1.1.1 修复了什么

- 修复 Windows 下 MCP 等待输入时 NX 批处理可能卡住的问题。NX 子进程使用独立的标准输入。
- 如果客户端未传入 `SPLM_LICENSE_SERVER`，启动器会从 Windows 当前用户和系统环境中读取已有设置，优先采用用户配置。进程中明确设置的值优先级最高。仍需有效的 NX 和 CAM 许可。

## 下载与升级

从 [GitHub 正式版](https://github.com/kamao6757-crypto/designcenter-local-copilot/releases/tag/nx-skill-cnc-v1.1.1) 选择安装方式。

| 文件 | 适用方式 |
|---|---|
| `nx-skill-1.1.1-cnc.zip` | 完整插件，含 Skill、MCP、示例、说明、NX 菜单源文件和实时桥构建脚本 |
| `nx_skill-1.1.1-py3-none-any.whl` | Python 3.9 及以上版本的命令行和 MCP 服务。需要 NX 菜单或实时桥时请下载完整 ZIP |
| `SHA256.txt` | 两份安装包的 SHA-256 校验值 |

下载后，在下载目录打开 PowerShell，用 `Get-FileHash` 核对相应文件。升级已有安装时，使用运行 MCP 的同一 Python 解释器。

```powershell
Get-FileHash .\nx_skill-1.1.1-py3-none-any.whl -Algorithm SHA256
python -m pip install --upgrade .\nx_skill-1.1.1-py3-none-any.whl
python -m nx_skill --version
python -m nx_skill cam inventory
```

若选择完整 ZIP，请解压到新目录。支持 Codex 插件的宿主可载入含 `.codex-plugin` 的 `nx-skill` 根目录。插件通过 `.mcp.json` 从自己的 `src` 目录加载 MCP，技能入口为 [skills/nx/SKILL.md](../skills/nx/SKILL.md)。仅用命令行时，在解压后的 `nx-skill` 目录执行以下命令。

```powershell
$env:PYTHONPATH = (Resolve-Path .\src).Path
python -m nx_skill --version
python -m nx_skill plan "四轴联动加工"
```

单独配置 MCP 时，启动命令为 `python -m nx_skill.mcp`。升级后重启客户端，确认服务 `nx-skill` 报告版本 `1.1.1`，工具清单中可发现 29 个工具。工作区默认为用户目录下的 `NXSkillWorkspace`，可通过 `NX_SKILL_WORKSPACE` 指定。请避免重复注册同一服务。

## 这次可以做什么

| 加工方式 | 可复现的示例 |
|---|---|
| 数控车 | [外圆粗车和精车](../examples/cam/turning.json)，可指定刀号、每转进给、切深和余量 |
| 三轴 | [型腔粗加工](../examples/cam/mill-3axis.json)，可指定转速、每分钟进给及底面余量 |
| 3+1 与 3+2 | [固定方向加工](../examples/cam/indexed.json)，按实际切削向量核对刀轴方向 |
| 四轴联动 | [旋转粗精加工](../examples/cam/mill-4axis.json)，[单独改进给](../examples/cam/mill-4axis-update.json)后复核转轴是否保持一致 |
| 五轴联动 | [SIM08 样例](../examples/cam/sim08-5axis.json)，使用 NX 安装中的已有驱动几何重算变轴引导曲线工序 |

新增 `nx_cam_inventory`、`nx_cam_inspect`、`nx_cam_program`、`nx_cam_verify` 和 `nx_cam_post`。命令行对应 `cam inventory / inspect / program / verify / post`。这五个工具在独立 NX 批处理会话中工作，不直接操作机床。完整步骤见[中文数控编程指南](cam-multi-axis.md)。

可从已有加工工程重算，也可在同一零件内以独立的工件和毛坯实体新建加工设置。输出使用新文件名。刀路生成会核对程序顺序、有效切削段和指定参数。需要导出时选用机床登记的后处理器，并明确工序和单位。修复了没有安装实时桥时无效命令被误报为桥接离线的问题。

## 验证范围

本机重开 5 个工程、9 道工序，核对切削长度、事件数和指定参数。7 道铣削工序执行了 NX 过切及刀柄碰撞检查，均未报告问题。两道车削工序仅核对刀路和工艺参数。另生成车削、三轴、四轴和 SIM08 五轴共 4 份待审 NC。

四轴样例的粗、精加工均与 X 轴旋转相容。五轴样例的变轴工序有 1,359 次相邻移动切削段的刀轴变化。刀轴统计用于几何复核。实际机床运动仍需匹配后处理、机床模型和控制器进行验证。

安装包不含 Siemens 安装资源、机床样件、实际加工文件或授权数据。示例参数仅用于接口验证。未执行最终余料比较、整机 NC 仿真或实机试切。
