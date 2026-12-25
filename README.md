# Genesis 数字生命实验室　V1.0

绿色生产者靠停下恢复能量，红色消费者靠捕食生存。每个小球有独立的身体、能量、谱系、感知和可遗传神经网络。你可以从零连接开始，观察几次分裂后第一条能驱动移动的连接如何出现，再追踪它留给哪些后代。

[启动后进入实验室](http://127.0.0.1:8765/) · [五个原理演示](http://127.0.0.1:8765/lessons.html) · [视频曲线对照](reports/alignment.html) · [自然演化与通信](reports/experiments.html) · [验证记录](reports/验证记录.md) · [参考片](https://www.youtube.com/watch?v=qwrp3lB-jkQ)

![实验室实时视图](reports/preview.jpg)

## 在 Windows 上启动

1. 解压整个文件夹，双击 `Start.cmd`。本机已准备好环境。Windows x64 离线版自带 CPU 运行环境。源码版换机时需要 `uv` 或带 `py` 启动器的 Python 3.12，首次安装依赖需要联网。第一次编译数值内核会稍慢。
2. 进入 [本机实验室](http://127.0.0.1:8765)。若已经启动，会直接进入同一世界。Chrome 或 Edge 建议开硬件加速。模拟和页面都在本机运行。
3. 按空格运行或暂停。第一次推荐点一个正在追逐的红球，看左侧视野与右侧神经图，再按 `F`。按 `Esc` 返回实验室。
4. 想对照原片，点「新建世界 → 视频开局 → 轨迹校准 → 开始实验」，再按 `L` 进入 15 倍延时总览。也可从[校准开局设置](http://127.0.0.1:8765/#video-trace)进入，点击「开始实验」才会切换世界。想看未做分支筛选的样本，可选「胜负与时间」「种群消长」或更换种子。
5. 关闭标签页后，引擎仍会运行。退出时用「环境调节 → 保存并停止引擎」，或在启动窗口按 Ctrl+C。默认启动会恢复上一次的自动存档。替换世界前请先存到个人槽位。

| 入口 | 用途 |
|---|---|
| 演化样本 | 种子 314，从空网络演化到第 480 秒的存档，1,543 绿、167 红，最高第 22 代。从这里开始开启灭绝回补，适合持续观察。 |
| 视频开局 | 从画面估计约 250 绿、17 红和世界密度，空网络，默认关回补。两个单种子样本和一个按参考曲线筛选随机子流的「轨迹校准」样本。均可调容量、改初始种子。`genesis/video.json` 保存固定参数和随机种子。 |
| 自由实验 | 默认 1,000 绿、100 红。可选空网络、随机网络或已有演化基因库，初始总数 1 到 100,000。 |
| 扩展生态 | 身体可进化，静止恢复受附近密度影响。个体读取能量、记忆和附近信号，可以控制攻击与延迟分裂。 |
| 种群危机 | 种子 10 的第 750 秒，953 绿、416 红，关闭自动回补。可存到槽位，分别调整代谢或冷却时间，在同一起点对比结局。 |

### 三种观察方式

- **对照视频。** 主界面右下角「?」打开[视频曲线对照](http://127.0.0.1:8765/reports/alignment.html)。本机工作目录保留了原片的公开转载画面与实机录像，支持双画面、暂停、调速和按仿真时间跳转。直接打开报告文件或在无视频的发布包中运行时，仍可比较曲线和数据。两份压缩包均不含视频。
- **比较你自己的实验。** 用任意「视频开局」启动仿真，点「生态总览 → 种群变化 → 本轮对照」。如果正在延时总览，先按 `Esc`。实线显示本轮实际种群占各自容量的比例，虚线为参考片的估计。可以随时暂停、拖动查看各点、切换 60 个留出点或 62 个筛选点。平均绝对误差和相关系数只计算已到达且有记录的点。改变种子或分裂速度后即可看到差异。这个面板由浏览器读取两份测量 CSV，不会把目标数据发送给仿真引擎。
- **观察无回补共存。** 在「视频开局 → 种群消长 → 设置种群容量」将消费者上限设为 50，使用默认种子 7536、CPU 和关闭回补。本机这次实验在 60 个仿真分钟后达到第 177 代，两类个体仍存活。将上限改成 80 或把种子换为 88，对比结果。[容量实验](reports/experiments.html)
- **理解规则。** 从「新建世界 → 原理演示」打开单独页面。五个小实验分别说明能量与休息、捕食与消化、视觉与转向、分裂与变异、群体预警。可选三组条件、拖动进度、空格暂停、左右键逐帧查看。预警实验还可切换 24 个验证种子。示例独立运行，不替换当前世界。

### 操作

| 操作 | 效果 |
|---|---|
| 拖动、滚轮、点击小地图 | 平移、以指针为中心缩放、快速切换位置 |
| 点击小球或「个体观察」中的跟踪按钮 | 跟随个体，查看视野、神经网络、身体基因、最近祖先及存活子代 |
| 空格 / `.` / `0` | 暂停或运行 / 单步 / 全景和近景切换 |
| `V` / `T` | 显示或隐藏选中个体的视觉射线和轨迹 |
| `F` / `L` / `Esc` | 原片视图 / 四图延时总览 / 退出当前模式 |
| 调色板图标 | 按隐藏节点变异产生的谱系分支染色，关闭后恢复红绿分组 |
| 回放滑条 | 回看本次页面收到的采样帧。回放会暂停世界，空格播放或暂停回放，「实时」返回 |
| 生态总览 | 种群变化、平均在世年龄、群体行为、事件、导出当前实验 CSV |
| 环境调节 | 调整变异、恢复、代谢、消化、分裂、进食对分裂的贡献、回补和通信，投放历史个体或导入基因 JSON |

画面下方的实际倍率随硬件和密度变化。顶部 0.25 到 1,000 倍是请求值，1,000 倍可用来尽快跑完实验。每个物理步都执行。浏览器按自己的刷新速度接收状态。

## 演化规则

- 固定 60 个物理步每秒，每 4 步更新感知与决策，每 6 步检查分裂。每个方向通过空间网格查找和圆相交的最近个体。异类给正输入，同类给负输入，越近幅值越大。无命中输入为 0。
- 经典规则下，24 条射线和一个偏置驱动转向和速度。绿球视角 360°、视距 108，红球视角约 52°、视距 198。初代的空网络不会主动移动，接触、挤压和繁殖仍然发生。
- 绿球速度低于 5 时视作近乎静止并恢复能量，超过该阈值时消耗能量。耗尽能量后休息到恢复 31 点。经典默认分裂阈值为 11 秒。初代进度随机，子代从 0 开始。红球耗尽能量后死亡，默认一次有效进食恢复 47 点能量，消化期 1.5 秒。期间仍可捕杀，无法从中再获能量和分裂进度。
- 经典默认红球初代进度 75%，首次有效进食可分裂，子代默认需 4 次有效进食。实际进度还乘以环境倍率。经典分裂时保留亲代，子代得到初始能量，扩展生态中亲子平分能量。
- DEAP Toolbox 注册个体初始化、克隆、突变、批量后代和精英筛选。每个基因组有十个身体参数、两个网络计数和最多 96 条有向连接，最多 16 个隐藏神经元。突变能调整权重、加入连线和拆分连接来生成神经元。靠存活和分裂传递基因，世界连续推进。实现采用神经进化和无性繁殖，未实现 GP 表达式树、完整 NEAT 或反向传播。
- 扩展生态使用 32 输入和 7 输出。它保留 2 路短时记忆和 3 路局部信号，通信半径 80，发射与接收内容由网络决定。环境调节页可关闭通信，或只允许红球、绿球中的一方发信。分裂意愿允许个体延后分裂。攻击强度、防御、体型、视距、神经规模等会影响代谢或冲突代价。
- 两类个体出现多个可遗传的分支。新隐藏节点产生新的分支编号。存活分支数表示谱系多样性的一种近似。方向一致度为移动个体单位朝向向量均值的长度。两项指标都不能单独证明群体已经学会协作。
- 世界边界反射，面积随初始密度和总数调整。自由实验与扩展生态的容量默认为 `max(64, floor(1.7 × 初始绿球))` 和 `max(32, 6 × 初始红球)`。达到容量时，已具备条件的个体随机竞争空位。视频开局另设容量。新建窗口展开「设置种群容量」可以覆盖这两个上限，填 0 使用自动值。回补开关启用后，如某一类灭绝，每个仿真秒检查并用历史表现好的基因补回一小批。手动投放、导入和自动回补均记录事件。

## 保存与复现

- 引擎只在 `127.0.0.1` 上监听。一个进程运行一个世界，同端口的多个浏览器窗口共享控制。依赖、编译缓存与数据保存在 `%LOCALAPPDATA%\GenesisLab`，自动存档和三个个人槽位默认在 `data` 子目录。设置 `GENESIS_HOME` 或命令行 `--home` 可以更换数据目录。多个引擎请使用不同端口和数据目录。
- 每隔约 120 秒实际时间检查自动保存。快照包含个体数组、基因、激活值、随机数状态、最近统计及事件，通过临时文件和原子替换写盘，禁用 pickle。请只打开信任的本地存档。恢复后可从存档中间的物理步继续。同一版本、设备和参数可以复跑，CPU 和 CUDA 的浮点差异会逐步放大。
- 世界保存最近 1,200 个逐秒样本。运行时 SQLite 追加本次实验的观测值，界面可导出当前实验。重新打开快照会启动新的实验记录，开头包含快照保留的历史。家族档案保存最近 131,072 个创建记录，界面最多显示 14 级祖先、20 个存活子代。
- 回放保存在当前页面，约 150 毫秒采一帧，最多 600 帧或约 64 MiB。大种群能回看的时段更短。回放是观察用的画面采样。要干预过去的世界，请先保存槽位再加载。
- `step` 为物理步，除以 60 得到仿真秒。`kills` 包含消化时的击杀，`fed` 只统计实际获得能量的进食。`generation` 是历史最高代数。`rescues` 统计自动回补次数。`movingGreen/Red` 用绝对速度大于 5 的阈值，群体行为面板用相对速度超过个体上限 10% 的阈值。

## 运行与开发

在项目根目录的 PowerShell 执行。以下命令相互独立。启动器复用指定端口上已运行的 Genesis，要让设备和开局参数生效，请先退出同端口的引擎。

```powershell
.\Start.cmd -Check
.\Start.cmd -Check -CpuOnly
.\Start.cmd -Trace -Paused
.\Start.cmd -Video -Paused
.\Start.cmd -Fresh
.\Start.cmd -Restore
```

`-Fresh` 进入演化样本，`-Trace` 从头进入「轨迹校准」，`-Video` 进入「胜负与时间」。`-CpuOnly` 固定 CPU。`-NoBrowser` 只启动引擎。自动模式在初始 1,000 个体以上尝试 CUDA，检测或运行失败时切回 CPU。手动强制 CUDA 需要兼容的 NVIDIA 驱动、CUDA 12 工具链和 `requirements-gpu.txt`。渲染使用 WebGL 2，不可用时回退到 Canvas 2D。

```powershell
$py = "$env:LOCALAPPDATA\GenesisLab\python\Scripts\python.exe"
$env:NUMBA_CACHE_DIR = "$env:LOCALAPPDATA\GenesisLab\jit"
& $py -m genesis --headless --video --seconds 900 --output artifacts/video-test
& $py -m genesis --headless --video trace --seconds 900 --output artifacts/trace-test
& $py -m genesis --headless --video cycles --cap-red 50 --seconds 3600 --output artifacts/coexist
& $py -m genesis --headless --mode eco --start random --seed 7 --seconds 600 --output artifacts/eco
& $py -m genesis --headless --load genesis/colony.npz --seconds 3600 --output artifacts/soak
& $py -m genesis --headless --load artifacts/eco/world.npz --seconds 60 --output artifacts/continued
```

无界面实验输出 `series.csv`、`report.json` 和 `world.npz`。指定 `--load` 会沿用快照内世界参数，可以用 `--backend cpu` 切换设备。`--video` 对应「胜负与时间」，`--video cycles` 对应「种群消长」，`--video trace` 对应「轨迹校准」。可另指定种子、两类容量和是否回补。图形界面使用自定义参数时需要加 `--fresh`。

### 验证与录制

```powershell
uv pip install --python $py -r requirements-test.txt
& $py -m pytest -q
& $py tools/benchmark.py
& $py tools/scale.py --backend cuda
& $py tools/contest.py
& $py tools/signals.py
& $py tools/train_alarm.py
& $py tools/endurance.py
& $py tools/calibrate.py
& $py tools/report.py
& $py tools/fit_video.py --grid reports/calibration-grid.json --workers 4
& $py tools/render_demo.py --lapse
& $py tools/render_demo.py --lapse cycles
& $py tools/render_demo.py --lapse trace
& $py tools/compare.py
& $py tools/report_test.py
& $py tools/render_demo.py
& $py tools/package.py
& $py tools/portable.py
```

- `benchmark.py`、`calibrate.py` 和默认 `scale.py` 包含 CUDA 实验。参数筛选使用 CPU，几百组实验需要一些时间。`fit_video.py` 会复用 `artifacts/fit` 中同名的候选记录。它根据 `reports/reference-curve.csv` 评分，运行仿真的代码不读取这份文件。`--verify 候选编号` 用完整视觉复跑，编号是 `reports/fit.csv` 的 `params` 列。`compare.py` 检查录像的逐秒数据和入选候选的记录。
- `tools/condition.py` 从 10 组已测参数开始，用不同的随机子流做离线条件采样。可执行 `& $py tools/condition.py --verify reports/conditioned.json` 从头复现校准样本。完整搜索配置与选择偏差详见[验证记录](reports/验证记录.md)。`tools/select_trace.py` 会更新内置校准样本和筛选记录。早期样本可用 `& $py tools/condition.py --verify reports/first-trace.json` 单独复核。
- `train_alarm.py` 默认只复测已保存的通信网络。加 `--train` 会用 DEAP 重新训练并更新 `genesis/alarm.json`。实验规定了观察者与接收者的分工，训练优化连接权重。
- `portable.py` 只适用于用 uv 安装的干净 Windows x64 Python 3.12，离线包构建时在中文与空格路径解压，隔离系统 Python 和 uv，检查导入路径及前 11 秒的仿真记录，再通过启动器实际测试页面、单步、自动存档、恢复和退出。已缓存依赖时可加 `--offline`。
- `render_demo.py` 要求本机有 Chrome 和 FFmpeg。录像由真实引擎固定步进，逐帧调用页面同一套 WebGL 渲染器。`--lapse` 输出 15 倍延时视频和逐秒数据，无参数输出 31 秒功能展示。两者均为无声视频。可选的 `check_media.py` 校验本机全部视频的帧数、编码、音视频轨和解码结果，要求 FFmpeg、FFprobe 和对应的本地文件。文件名与校验值见[媒体清单](reports/media.json)。
- `reference_curve.py` 和 `ending.py` 是可选的离线测量脚本，需 OpenCV 和本地 `reference/qwrp3lB-jkQ*.mp4`。项目包包含观测数据，参考片单独存放。`render_comparison.py` 可将参考片与本机校准录像做成并排对照，另需 Pillow、FFmpeg、FFprobe、Windows 的微软雅黑与 Consolas 字体。`breed.py` 从真实演化群体筛选基因，执行后会更新项目自带样本和基因库。
- 浏览器端到端验证会覆盖测试槽位并创建世界，使用专用目录。下面第一条命令在单独终端中运行。另一终端设置相同的 `$py` 后执行其余命令。`browser_scale.py` 需要 CUDA。

```powershell
& $py -m genesis --port 18765 --home "$env:LOCALAPPDATA\GenesisLab\e2e" --paused --no-browser
& $py tools/browser_test.py 18765
& $py tools/run_compare_test.py 18765
& $py tools/lessons_test.py 18765
& $py tools/canvas_test.py 18765
& $py tools/browser_scale.py 18765
# 以下两行使用本机单独存放的参考片和实机录像
& $py tools/watch_test.py 18765
# 可选。$mediaPy 指向已安装 OpenCV、NumPy、Pillow 的 Python
$mediaPy = "python"
& $mediaPy tools/ending.py
& $mediaPy tools/render_comparison.py --output artifacts/Genesis-Compare.mp4
& $py tools/check_media.py --comparison artifacts/Genesis-Compare.mp4
Invoke-RestMethod -Uri 'http://127.0.0.1:18765/api' -Method Post -ContentType 'application/json' -Body '{"cmd":"stop"}'
```

## 代码地图

| 文件 | 职责 |
|---|---|
| `genesis/model.py`、`presets.py`、`video.json` | 属性布局、参数边界和初始世界配置 |
| `genesis/world.py` | 同步感知、运动、冲突结算、繁殖、族谱和观测 |
| `genesis/lessons.py`、`alarm.py` | 独立微型实验、信号与无通信组对照 |
| `genesis/evolution.py` | DEAP 个体、突变操作、稀疏网络、批量后代 |
| `genesis/kernels.py` | Numba 感知、推理、碰撞、能量、分裂检查 |
| `genesis/cuda.py`、`cuda.cu` | CUDA 射线、稀疏神经网络推理和大规模碰撞候选 |
| `genesis/storage.py`、`server.py` | 快照、SQLite、HTTP 控制、二进制 WebSocket 帧 |
| `web/` | 原生 JavaScript，WebGL 着色器、Canvas 图表和中文实验室 |
| `tests/`、`tools/`、`reports/` | 自动化验证、批量实验、完整数据和交互报告 |

## 相关公开实现

- [Pikurrot / natural-selection](https://github.com/Pikurrot/Natural-Selection/) 与这个题目接近，展示红绿双方通过视野、神经网络和代际突变适应环境，使用 C++ 模拟、Python 展示。这里只将它列作阅读参考。
- [davidrmiller / biosim4](https://github.com/davidrmiller/biosim4) 适合对照基因如何编码神经连接、二维网格如何提供感知，以及如何记录多样性。
- [chrxh / ALIEN](https://github.com/chrxh/alien) 适合进一步研究 GPU 粒子环境、软体、多细胞结构和单细胞神经控制。
- [DEAP](https://github.com/DEAP/deap) 提供本项目使用的演化算法工具箱。未找到可确认属于参考片作者的同版源码。这里的仿真模型根据公开画面、实验对照与项目需求独立实现。
