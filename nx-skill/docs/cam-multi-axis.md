# NX 数控编程接入指南

`nx-skill` 通过本机 NXOpen 在独立批处理会话里创建、重算和复核刀路。支持两种起点。已有 Manufacturing 工程可以沿用组、刀具、工序和驱动几何。普通零件需要在同一 `.prt` 中有可分别识别的工件与毛坯实体，配方通过 `setup` 创建加工设置。程序另存新文件，原件保留。

## 从示例开始

在项目根目录运行以下 PowerShell 命令。每次创建独立工作区，脚本生成一个长方体件、一个沿 Z 轴的车削轴件和一个沿 X 轴的旋转铣削轴件。示例中的尺寸、刀具、余量、进给和转速只用于验证接口。

```powershell
$env:PYTHONPATH = (Resolve-Path .\src).Path
$w = Join-Path (Get-Location) ('.work\cam-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $w | Out-Null
Copy-Item .\examples\cam\* -Destination $w
python -m nx_skill plan "四轴联动加工"
python -m nx_skill --workspace $w cam inventory
python -m nx_skill --workspace $w journal run make_parts.py
python -m nx_skill --workspace $w cam inspect shaft.prt --faces
python -m nx_skill --workspace $w cam program turning.json
python -m nx_skill --workspace $w cam verify shaft_cam.prt
```

按需替换 `cam program` 的配方名。每个输出文件名只使用一次。要单独检查通用车削后处理，可在轴件复核后运行 `python -m nx_skill --workspace $w cam post turning-post.json`。这份[车削导出配方](../examples/cam/turning-post.json)选择 `LATHE_2_AXIS`，需结合实际控制器重新确认刀号、偏置和程序格式。

| `mode` | 示例 | 结果和适用范围 |
| --- | --- | --- |
| `turning` | [turning.json](../examples/cam/turning.json) | 在 `shaft_cam.prt` 中建立主轴坐标系、外圆车刀、粗车及精车。粗车留量 0.45 mm，精车留量为零 |
| `3-axis` | [mill-3axis.json](../examples/cam/mill-3axis.json) | 在 `mill_cam.prt` 中用立铣刀做型腔粗加工 |
| `3+1`、`3+2` | [indexed.json](../examples/cam/indexed.json) | `mill_indexed.prt` 分别演示 +Y 方向、空间斜向的定轴切削。第二个方向需要相应的机床自由度 |
| `4-axis-simultaneous` | [mill-4axis.json](../examples/cam/mill-4axis.json) | `rotary_cam.prt` 使用 `shaft_x.prt` 绕 MCS 的 X 轴旋转粗加工和精加工。粗加工分层切深 1.5 mm，零件和底面留量均为 0.3 mm，精加工留量为零。若面标识与本机不同，按 `inspect --faces` 返回值更新 `floorFaces` |
| `5-axis-simultaneous` | [sim08-5axis.json](../examples/cam/sim08-5axis.json) | 在西门子 SIM08 样件重算一道定位工序和一道变轴引导曲线工序，输出 `sim08_cam.prt` |

### 三轴与四轴导出

以下命令使用上面已建立的工作区。在本机 DC 2606，三轴示例使用 [MILL_3_AXIS](../examples/cam/mill-3axis-post.json)，四轴示例使用 [MILL_4_AXIS](../examples/cam/mill-4axis-post.json)。四轴示例的转轴沿加工坐标系 X 轴，导出的粗加工段含 X、A 同段变化。转轴布局不同的机床需要相应的后处理器。通用后处理有登记项也不代表能处理任意转轴布局。

```powershell
python -m nx_skill --workspace $w cam program mill-3axis.json
python -m nx_skill --workspace $w cam verify mill_cam.prt --gouge-check
python -m nx_skill --workspace $w cam post mill-3axis-post.json
python -m nx_skill --workspace $w cam program mill-4axis.json
python -m nx_skill --workspace $w cam verify rotary_cam.prt --gouge-check
python -m nx_skill --workspace $w cam post mill-4axis-post.json
```

已有工序只改进给时，可在生成四轴示例后执行 [mill-4axis-update.json](../examples/cam/mill-4axis-update.json)。这个配方按程序树顺序重算两道工序，另存为 `rotary_feed_cam.prt`。本机 NX 重开时，旋转粗加工构造器有时会返回默认的 +ZM。工具读取原刀路、旋转几何和 MCS，复核重算前后的转轴方向。若前后方向不一致，输出会被拦截。

```powershell
python -m nx_skill --workspace $w cam program mill-4axis-update.json
python -m nx_skill --workspace $w cam verify rotary_feed_cam.prt --gouge-check
```

### 五轴样件与后处理

以下命令沿用上面的新工作区，复制本机安装的 SIM08 样件、机床与夹具引用。缺少对应机床库或模板时，选择实际安装的工程并按检查结果修改配方。只有最后一条命令会导出 NC。

```powershell
$inventory = (python -m nx_skill --workspace $w cam inventory | ConvertFrom-Json).result
$sim = Join-Path $inventory.paths.machineLibrary 'sim08_mill_5ax'
Get-ChildItem -LiteralPath $sim -Recurse -Filter *.prt | Copy-Item -Destination $w
python -m nx_skill --workspace $w cam inspect smpl_sim08_5ax_sinumerik_mm.prt
python -m nx_skill --workspace $w cam program sim08-5axis.json
python -m nx_skill --workspace $w cam verify sim08_cam.prt --operation FACING_SIDE1 --operation VARIABLE_AXIS_GUIDING_CURVES --gouge-check
python -m nx_skill --workspace $w cam post sim08-post.json
```

[sim08-post.json](../examples/cam/sim08-post.json) 使用这个样件的 SINUMERIK 后处理器，导出 `sim08_review.nc`。更换机床时，重新检查 `machineLibref`、`availablePosts` 和 `programOrder`。有绑定机床时只允许该机床的登记项。未绑定机床时可选本机通用登记项。导出需要指定工序名、后处理器名和 `mm` 或 `in`。不接收用户提供的脚本路径。支持新文件 `.nc`、`.tap`、`.mpf`、`.ptp`。输出为空、工序状态不完整、顺序不符或 NX 返回非空警告文件时停止发布。后处理需要多文件或子程序时，另在 NX 中核对整套输出。

## 配方和复核约定

- 输入、输出和配方路径均相对工作区。已有 CAM 设置时省略 `setup`。新建设置时，`partBody`、`blankBody` 使用两个不同的本地实体名称或 `id`。`origin` 为原点，`xAxis`、`zAxis` 为正交方向，给出绝对坐标。车削使用 Z 主轴和 ZM-XM 工作平面。`setup.tools` 中车刀按当前 NX 模板创建，核实刀片方向、刀尖圆弧和刀架。刀具可用 `number` 指定独立的正整数刀号，写入后回读。名称前缀 `T01` 不会自动分配刀号。铣刀用 `MILL` 或 `BALL_MILL` 配合直径、长度、刃长和刃数。
- 单个工序可传 `operation` 重算，或用 `name`、`templateType`、`templateSubtype`、`program`、`method`、`tool`、`geometry` 新建。`mode` 选填，指定时执行相应的刀轴检查。新建工序可用 `cutAreaFaces` 传入切削区面标识。新建设置只从工件取面。已有工程可从本地实体取面，装配选面、曲线驱动和复杂变轴控制可先在 NX 工序中配置。工序名区分大小写，顺序必须与程序树一致。
- 使用 `setup` 或 `parameters` 时必须给出与源件一致的 `units`。长度单位为 mm 或 in。进给从 `feedPerMinute`、`feedPerRevolution` 中选一，分别表示每分钟和每转的进给量。`spindleRpm` 切换为固定转速。需要保留恒线速时省略此字段。`depthPerCut` 适用于粗车、旋转粗加工、型腔及等高铣。`partStock` 是车削等量余量或铣削零件余量，`floorStock` 是铣削底面余量。超出构造器能力的参数会报告失败。
- `parameters.fixedToolAxis` 为绝对刀轴方向，自动归一化，生成后用实际切削向量复核。定位模式要求单道工序内保持定轴。3+1 与 3+2 的分度可达性取决于机床。`rotaryAxis` 在旋转设置中指定 MCS 轴，`ROTARY_ROUGHING` 和 `ROTARY_FLOOR` 工序可用同名字段指定绕轴切削，须与新设置的轴一致。变轴加工需要合适的驱动几何和刀轴策略。
- `cam verify` 重新打开保存件，默认读取程序树中的全部工序，可重复指定 `--operation` 缩小范围。查看 `allPathsReady`、`cuttingPathVerified`、`events`、`cuttingLength`、`parameters` 和 `cuttingMotion`。`--gouge-check` 另查过切和刀柄碰撞。只有 `checked_no_findings` 表示所选工序在此次检查范围内未发现问题。`indeterminate` 和 `not_run` 均不能当作通过。未执行最终余料比较或整机运动仿真。

### 怎样解读联动证据

`changesDuringCut` 按相邻、发生刀位移动的直线、圆弧和螺旋切削段计数，排除快移、进退刀和钻孔循环。方向与位置变化阈值分别为归一化向量距离 `1e-6` 和零件单位 `1e-8`。`singleRotaryAxisCompatible` 检查切削单位向量是否落在同一平面上，独立方向残差阈值为 `1e-5`。绕单根固定轴旋转时，刀轴在该轴上的投影恒定。`inferredRotaryDirection` 给出由切削向量推算的转轴方向，正负号等价。新建旋转设置并指定四轴联动时，还会按实测方向核对所选 MCS 转轴。通用 `MILL_4_AXIS` 会合并检查所选工序的刀轴向量，方向不相容时停止导出。

明确要求四轴联动时需要观察到切削中变轴，并与单一转轴相容。五轴联动要求切削中变轴且方向超出单转轴能解释的范围。向量缺失、采样不足或特殊姿态可能无法证明指定模式，工具会停止发布。此时可检查 NX 驱动策略、刀位数据及机床运动学。刀位向量只能用于几何筛查，机床实际各轴运动需要用匹配的后处理、机床和控制器验证。

## 安装目录

本机安装根目录为 `D:\Program Files\Siemens\DC 2606`。项目会发现实际安装位置，也可通过 `--nx-root` 或 `NX_SKILL_NX_ROOT` 指定。

| 相对目录 | 内容 |
| --- | --- |
| `NXBIN` | `run_journal.exe`、NX 程序和内置 Python 模块 |
| `NXBIN\managed` | `NXOpen.dll` 和本版本的 `NXOpen.xml` API 签名及许可说明 |
| `UGOPEN\pythonStubs\NXOpen\CAM` | 与本机版本对应的 Python CAM 接口 |
| `MACH\resource\configuration` | `cam_general.dat`、`mill_multi-axis.dat` 等加工配置 |
| `MACH\resource\template_set` | `.opt` 工序模板清单及加载顺序 |
| `MACH\resource\template_part\metric` 和 `english` | 公制和英制模板，包括 `turning`、`centerline`、`hole_making`、`mill_rotary`、`mill_planar`、`mill_contour`、`mill_multi-axis` 和 `mill_multi_blade` |
| `MACH\resource\library\machine\installed_machines` | 机床模型、关联后处理和样件。`sim03_mill_4ax` 和 `sim08_mill_5ax` 内有对应的 `cam_setup` 示例 |
| `MACH\resource\postprocessor` | 通用后处理文件 |

`cam inventory` 直接检查这些资源。`cam inspect` 在真实 NX 会话中读取当前加工配置可以使用的模板和工序子类型。生成刀路需要相应的 CAM 许可。[Siemens 2606 加工功能介绍](https://blogs.sw.siemens.com/nx-manufacturing/whats-new-in-nx-for-manufacturing-2606-june-2026/)

## 已有 Manufacturing 工程的操作方式

1. 在 NX Manufacturing 中准备工件、毛坯、加工坐标系、刀具和加工方法。四轴定轴和 3+2 定位通过已定向的 MCS 或工序中的固定刀轴确定加工方向。四轴旋转精加工使用包含旋转轴和加工面的 `ROTARY_GEOM`。可变轴工序的驱动面、切削区和刀轴设置可在 NX 工序中准备好。
2. 把加工 `.prt` 和它引用的零件放入工作区。工序名称、组名和模板已知时，可直接用配方生成。需要补齐这些信息时用 `cam inspect`，同一加工设置可复用结果。若发现加载失败，先补齐引用文件。
3. 用 `cam program` 依配方顺序生成工序。`operation` 用于重算已配置的工序。新工序在指定的程序、方法、刀具和几何组下使用 NX 模板的参数。`ROTARY_ROUGHING` 和 `ROTARY_FLOOR` 可用 `rotaryAxis` 指定环绕加工的 MCS 轴，取值为 `X`、`Y` 或 `Z`。
4. 工具在同一次 NX 运行中检查工序有切削段，并确认新 `.prt` 已保存。常规重算可直接看返回的工序状态和切削长度。`Repost` 表示已有刀路，等待后处理。`5-axis vectors` 表示刀轴以向量形式存储，实机转轴运动取决于机床运动学和后处理。

```powershell
$nxInstall = 'D:\Program Files\Siemens\DC 2606'
$camWorkspace = 'E:\CAMWorkspace'
nx-skill --nx-root $nxInstall --workspace $camWorkspace cam program recipes/multiaxis.json
```

需要查零件内的工序或组名时，在同一工作区运行 `cam inspect parts/setup.prt`。需要了解本机 CAM 文件和模板资源时，用 `cam inventory`。

命令行可为 `inspect`、`program`、`verify` 和 `post` 传入 `--timeout` 秒数。配方路径、输入和输出 `.prt` 路径都以工作区为基准。有装配引用的输出应放在源加工零件所在的目录。程序要求新文件名，并在所有请求工序都生成有切削段的刀路后才发布结果，任何失败都会保留原始加工零件。

| 方式 | 模板与工序标识示例 | 几何条件 |
| --- | --- | --- |
| 数控车 | `turning` / `FACE_TURN`、`ROUGH_TURN`、`FINISH_TURN`、`GROOVE`、`THREAD_TURN`、`PART_OFF` | 主轴、工件与毛坯截面、切削区域和匹配刀片。螺距、槽边界和切断位置等专用参数在 NX 中配置 |
| 轴向孔加工 | `centerline` / `CENTERLINE_DRILLING`、`CENTERLINE_TAPPING` | 主轴中心线、孔深、钻头或丝锥 |
| 三轴铣削 | `mill_contour` / `CAVITY_MILL`、`AREA_MILL`、`ZLEVEL_PROFILE_STEEP`，`mill_planar` / `FLOOR_WALL` | 固定方向、工件、毛坯、适当的面或边界 |
| 钻孔与孔铣 | `hole_making` / `DRILLING`、`HOLE_MILLING`、`TAPPING` | 已配置的孔特征、刀具和循环 |
| 四轴定轴（3+1） | `mill_contour` / `CAVITY_MILL`、`mill_planar` / `FLOOR_WALL` | 每个切削方向可通过同一物理转轴分度到达，分度后固定该角度 |
| 四轴联动 | `mill_rotary` / `ROTARY_FLOOR`、`ROTARY_ROUGHING` | 已配置旋转轴、目标几何及适用刀具。粗加工还需要毛坯 |
| 3+2 定位 | `mill_contour` / `CAVITY_MILL`、`mill_planar` / `FLOOR_WALL` | 已定向的 MCS、固定刀轴以及工序所需的加工面或边界 |
| 五轴联动 | `mill_multi-axis` / `MULTI_AXIS_DEBURRING`、`VARIABLE_CONTOUR`、`VARIABLE_AXIS_GUIDING_CURVES`、`ZLEVEL_5AXIS` | 所用策略的驱动几何和可变刀轴。已有工序可直接重算 |

按加工区域遵循**先粗后精**。粗加工保留计划的精加工余量，必要时安排清残或半精，最后按目标几何和公差完成精加工。配方按切削顺序填写。

下面的配方先重算已配置的 `OUTER_ROTARY_ROUGH`，再创建同一区域的旋转精加工工序，随后重算另外两道精加工工序。工序和组名按 `cam inspect` 的结果填写。锁定的刀路需要在 NX 中由编程人员解锁后才可重算。

```json
{
  "part": "parts/setup.prt",
  "output": "parts/setup_programmed.prt",
  "operations": [
    {"operation": "OUTER_ROTARY_ROUGH"},
    {
      "name": "OUTER_ROTARY_FINISH",
      "templateType": "mill_rotary",
      "templateSubtype": "ROTARY_FLOOR",
      "program": "ROTARY_PROGRAM",
      "method": "MILL_FINISH",
      "tool": "BALL_D6",
      "geometry": "ROTARY_WORKPIECE",
      "rotaryAxis": "X"
    },
    {"operation": "INDEXED_SIDE_FINISH"},
    {"operation": "VARIABLE_AXIS_GUIDING_CURVES"}
  ]
}
```

## 四轴加工方式与装夹

### 选择定轴或联动

先遵循任务指定的加工方式。四轴定轴（3+1）在刀具退到安全位置后分度，切削期间保持转轴角度固定。平面、台阶、槽和孔可按可达的固定方向安排粗、精工序。同一装夹可共用 `MCS_MAIN`，按机床和后处理的支持选用工序内的固定刀轴矢量或局部 MCS。 [西门子固定刀轴说明](https://community.sw.siemens.com/s/article/save-the-specified-tool-axis)

任务允许联动且特征需要沿同一轴连续绕转时，可评估四轴联动。`ROTARY_ROUGHING` 适合圆柱类毛坯开粗，`ROTARY_FLOOR` 适合圆柱底面精加工。连续扭曲曲面可试用 `VARIABLE_CONTOUR` 的螺旋曲线驱动和 `AwayFromLine` 刀轴控制。用实际转轴中心线和机床运动学核对刀轴是否可达，再检查加工覆盖与残料。 [西门子旋转开粗](https://blogs.sw.siemens.com/nx-manufacturing/whats-new-in-nx-for-manufacturing-june-2021/) · [西门子圆柱底面精加工](https://blogs.sw.siemens.com/nx-manufacturing/nx-cam-9-providing-industrial-strength-cam-for-complex-part-machining/)

### 换装夹与传递 3D IPW

根据加工面法向、孔轴和刀柄净空，优先在当前装夹完成可达特征。若倒扣或斜孔超出当前转轴能达到的切削方向，或被夹具遮挡，再规划下一次装夹。为第二序建立实际定位基准和姿态，并按控制器及后处理映射工件零偏，例如 `G54` 和 `G55`。 [西门子装夹案例](https://community.sw.siemens.com/s/article/Back-Counter-Bore-Milling-using-Generic-Feature-Operation-in-NX-CAM) · [SINUMERIK 零偏手册 §8.1](https://cache.industry.siemens.com/dl/files/554/74475554/att_56792/v1/PGsl_0313_en_en-US.pdf#page=149)

生成前序结束时的 3D IPW。在下一装夹的 `Blank Geometry` 中选择 `IPW`，从前序 `WORKPIECE` 或其外部 `.prt` 引用该状态，按同一零件基准对齐到新的装夹姿态。前序刀路变更后，刷新第二序的 IPW 并重新核对。需要按前序余料计算的工序可选用 `ThreeDimension`。 [西门子跨装夹 IPW 技术说明](https://blogs.sw.siemens.com/nx-manufacturing/let-nx-cam-create-your-in-process-material-models-automatically/)

### 验收刀路与加工结果

交付要求复核保存后的 `.prt` 时，在一次 NX 会话内一起核对工序范围、程序顺序和定轴角度。要求验收过切及残料时，精加工完成后将最终 3D IPW 与目标模型比较，在要求加工的区域分别检查过切和残料，并记录判定公差与 IPW 分辨率。把这项比较纳入同一次复核。 [西门子余料分析](https://blogs.sw.siemens.com/nx-manufacturing/whats-new-in-nx-for-manufacturing-january-2019/)

需要验收机床动作时，用匹配实际机床和控制器的后处理 NC 进行仿真，并在模型中使用对应的夹具和刀具，检查分度过渡、转轴限位和碰撞。 [西门子机床与 NC 仿真](https://blogs.sw.siemens.com/nx-manufacturing/how-nx-cam-simulation-capabilities-validate-machines-and-processes/)

## MCP 调用

| 工具 | 参数和结果 |
| --- | --- |
| `nx_cam_inventory` | 无参数。离线列出安装资源、机床后处理登记项和加工方式 |
| `nx_cam_inspect` | `part`，可选 `faces: true`。读取实体、组、激活模板、程序顺序和后处理器 |
| `nx_cam_program` | 直接传入编程配方对象。所有请求工序生成有效刀路并通过复核后，发布新 `.prt` |
| `nx_cam_verify` | `part`，可选 `operations` 工序名数组、`gougeCheck: true`。重开检查，不保存更改 |
| `nx_cam_post` | `part`、`output`、`operations` 工序名数组、`postprocessor`、`units`。单独导出待审 NC |

后四项接受正整数 `timeout`，单位为秒。`nx_prepare_session` 和命令行 `plan` 能离线返回数控工艺路线及工序结构。诊断时分别查看工具是否执行成功、刀路是否就绪和检查结果。任何命令都不会连接机床执行加工。
