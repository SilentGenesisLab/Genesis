# Genesis V1.0 整体项目架构

[使用说明](README.md) · [实验与验证](reports/验证记录.md) · [本机实验室](http://127.0.0.1:8765/) · [原理演示](http://127.0.0.1:8765/lessons.html)

**一个进程管理一个交互世界，一个小球持有一套可遗传的神经连接。** 浏览器发指令、接收状态和绘图。Python 负责推进时间，世界对象 `World` 负责个体及环境规则。无界面实验、教学场景和交互界面复用同一个仿真内核。

## 1. 从哪里进入

`Start.cmd` 调用 `launch.ps1`，选择运行环境并启动 `python -m genesis`。程序在 [`__main__.py`](genesis/__main__.py#L79) 分流。图形模式运行本地服务，无界面模式直接调用 `World.run()`，不需要浏览器。

```mermaid
flowchart TD
    UI["浏览器 · web/app.js + renderer.js"] -->|"HTTP 控制与 WebSocket 拉取"| Service["本地服务 · Starlette / Uvicorn"]
    Service -->|"二进制状态帧"| UI
    Service --> Engine["Engine · 控制时间、暂停、速度和存读档"]
    Engine -->|"step()"| W["World · 个体、环境、随机状态和谱系"]
    Engine <-->|"保存与恢复"| NPZ[("NPZ 世界快照")]
    Engine -->|"逐秒观测"| SQL[("SQLite 实验记录")]
    CLI["无界面实验 / 批量工具"] -->|"run(steps)"| W
    CLI --> Out["CSV / JSON / NPZ"]
    Service -->|"独立教学世界"| Lesson["lessons.py / alarm.py"]
    Lesson --> W
    W --> K["kernels.py · Numba 物理与感知"]
    W --> GPU["cuda.py + cuda.cu · 可选并行计算"]
    W --> G["evolution.py · DEAP 克隆与突变"]
    C["model.py · 配置和数组布局"] -.-> W
    C -.-> K
    C -.-> G
```

图中的 `World` 表示同一套代码。教学实验和命令行实验各自创建实例。多个标签页连接同一个端口时，共享该端口的交互世界，暂停和换世界都会对其他页面生效。要同时运行两个互不干扰的交互世界，请给它们分别指定 `--port` 和 `--home`。

### 代码目录

```text
Genesis/
├── Start.cmd · launch.ps1        Windows 启动与环境管理
├── genesis/                      Python 服务、仿真和实验核心
│   ├── __main__.py · server.py   启动、命令行实验、HTTP 与 WebSocket
│   ├── world.py · model.py       时间步、个体数组、世界配置
│   ├── kernels.py · cuda.*       空间索引、感知、神经推理与物理计算
│   ├── evolution.py              神经网络与身体性状的遗传、变异
│   ├── storage.py · presets.py   存读档、观测记录与预设
│   └── lessons.py · alarm.py     独立教学场景和群体预警实验
├── web/                          交互界面、渲染、图表、回放与对照
├── tools/                        无界面实验、校准、性能测试、打包
├── tests/                        世界、接口、命令行、GPU、采样和报告测试
├── reports/                      可阅读的实验报告与验证记录
├── reference/                    本地参考材料
└── artifacts/                    本地实验输出、截图与录像
```

运行主世界只需要启动服务。离线工具按需单独运行，参考素材和录像均可缺省。用户存档保存在项目目录外，和开发时的实验输出分开。

## 2. 一个仿真秒发生什么

[`Engine.loop()`](genesis/server.py#L271) 按实际经过的时间和目标倍率安排步数。[`World.step()`](genesis/world.py#L399) 每次推进 1/60 个仿真秒。倍率只影响单位实际时间内请求执行多少步。浏览器刷新和神经网络决策各有自己的频率。

| 顺序 | 执行时机 | 数据变化 | 代码位置 |
|---|---|---|---|
| 感知和决策 | 步首的计数为 4 的倍数，每仿真秒 15 次 | 基于当前位置建立空间网格，计算 24 条射线的最近命中，用各自网络计算动作。其余物理步沿用最近输出 | [`World.decide`](genesis/world.py#L194) |
| 运动和代谢 | 每一步 | 更新朝向、速度、边界反射、能量、分裂进度和冷却 | [`_move_one`](genesis/kernels.py#L269) |
| 接触和死亡 | 每一步 | 重新索引位置，处理接触、攻防、捕食、推开和死亡，压紧存活个体数组 | [`collide`](genesis/kernels.py#L346) · [`_remove`](genesis/world.py#L227) |
| 分裂和变异 | 步末每 6 步检查一次，需有容量 | 筛出达标亲代，复制并突变基因，注册子代 ID、父代、分支与代数 | [`candidates`](genesis/kernels.py#L500) · [`split`](genesis/world.py#L314) |
| 观测和可选回补 | 每 60 步 | 开启回补时先处理灭绝种群，再记录种群、年龄、谱系和捕食等指标 | [`_restore`](genesis/world.py#L391) · [`record`](genesis/world.py#L498) |

经典模式下，绿球低速停留时恢复能量，红球通过有效进食恢复能量。红球在消化期内仍会击杀，但只有消化期结束后的有效进食才增加能量和分裂进度。扩展生态加入攻击意愿、护甲、生命值和攻击代价，冷却期间禁止再次攻击。

## 3. 每个小球的“大脑”在哪里

[`model.py`](genesis/model.py) 规定字段和容量。[`World.__init__`](genesis/world.py#L81) 按容量预分配 NumPy 数组。第 `i` 行共同描述当前占用该槽位的个体，只有 `[:n]` 为存活区。死亡后会用尾部存活个体填补空位，外部跟踪和谱系必须使用个体 ID。下标会变化。

| 数组 | 每个体的布局 | 作用 |
|---|---|---|
| `s[i]` | 19 个 float32 | 位置、速度、能量、分裂进度、冷却、记忆和信号等动态状态 |
| `b[i]` | 10 个 int64 | 身份、种类、亲代、祖先、代数、出生时刻、捕食与子代计数 |
| `g[i]` | 300 个 float32 | 10 个身体参数、2 个网络计数、最多 96 条连接。每条连接保存源节点、目标节点、权重 |
| `act[i]` | 55 个 float32 | 32 个输入槽、最多 16 个隐藏节点、7 个输出槽的当前激活值 |

| 规则 | 经典模式 | 扩展生态 |
|---|---|---|
| 输入 | 24 条视线和 1 个偏置 | 另加 3 路信号、2 路短期记忆、能量和局部密度，共 32 个输入 |
| 输出 | 转向、推进 | 另加攻击、分裂意愿、3 路发信，共 7 个输出 |
| 遗传 | 连接权重与结构可变 | 身体性状也会突变，身体和神经规模影响代谢 |
| 协作通道 | 通过相对位置、接触等相互影响 | 可叠加通信半径 80 的局部信号，能限制发送方 |

两类小球默认都用 24 条视线。绿球覆盖周围 360°，视距 108 个世界单位。红球覆盖前方 52.2°，视距 198。红球能看到更远的前方目标，侧后方有盲区。可在 [身体参数](genesis/model.py#L31) 查看两种配置，在 [射线分布](genesis/kernels.py#L59) 查看角度计算。

异类的视觉输入为正，同类为负，越近绝对值越大。网络按拓扑顺序累积权重并应用 `tanh`。短时记忆和上一次发出的信号存放在状态数组中，下一次决策再读取。详见 [视觉](genesis/kernels.py#L85)、[神经推理](genesis/kernels.py#L159) 和 [输入处理](genesis/kernels.py#L186)。

[DEAP Toolbox](genesis/evolution.py#L154) 注册创建、克隆、突变、批量后代和精英选择。普通世界依靠生存和分裂传播基因，采用无性繁殖和神经进化，没有反向传播训练或 GP 表达式树。分裂时亲代保留，子代继承基因，可能改变权重、新增连接或拆出隐藏节点。子代激活值和记忆从初始状态开始。新隐藏节点会得到新谱系分支号。生产者和消费者是两个生态角色，分支号用于观察谱系多样性。

群体行为来自局部交互。[输入内核](genesis/kernels.py#L186) 对附近个体上一次发出的信号按距离加权，自身不参与求和。[输出内核](genesis/kernels.py#L231) 用本轮转向和推进更新两项短时记忆，再写入下一轮要发出的信号。没有统一指挥红球或绿球的网络。验证协作效果时应固定初始条件，比较通信开关、发信方限制和不同种子的实验结果。

## 4. 一条真实调用链

在独立 CPU 世界中，从「轨迹校准」预设重跑。以下是红球 **#813** 的实际记录，步号为执行完该步后的值。

| 步号 | 仿真时间 | 观察 |
|---:|---:|---|
| 762 | 12.70 秒 | 亲代 #252 的神经网络没有连线。新生的 #813 有两条连线，偏置和第 15 条视线各通向推进输出。 |
| 776 → 777 | 12.95 秒 | 第 15 条视线命中绿球 #595，输入约 0.8034，推进输出从 0.0108 变为 0.8174，单步后的速度从 1.04 增到 23.41。 |
| 789 | 13.15 秒 | 发生 `eat(813, 595)`，能量升到 100，消化冷却设为 2 秒，分裂进度增到 0.316875。 |
| 2,159 | 35.98 秒 | 总计击杀 6 次，其中 4 次有效进食，进度 1.2675，达到分裂阈值。 |
| 2,160 | 36.00 秒 | #813 产生第二代 #1007。这个子代的两条连接与亲代相同，亲代继续存活。 |

该样本说明从刺激到动作再到遗传的路径。#813 只有推进连接，数据支持它看到目标后加速，不能据此推断它学会了转向追逐。

在 Genesis 根目录执行下面的 Python 代码即可核对。它仅创建一个内存世界，不连接正在运行的实验室。

```python
from math import isclose
from genesis.model import BIAS, E, EATEN, FED, PARENT, PROG, THRUST, V
from genesis.presets import video_config
from genesis.world import World

w = World(video_config(profile="trace", backend="cpu"))
ray = 14  # 视线从 0 开始编号
for tick in (762, 776, 777, 789, 2159, 2160):
    w.run(tick - w.clock)
    a = w.inspect(813)
    nodes, state = a["nodes"], a["s"]
    print(tick, nodes[ray], nodes[THRUST], state[V], state[E], state[PROG], a["children"])
    if tick == 762:
        assert a["b"][PARENT] == 252 and w.inspect(252)["edges"] == []
        assert {(src, dst) for src, dst, weight in a["edges"]} == {(BIAS, THRUST), (ray, THRUST)}
    elif tick == 776:
        assert nodes[ray] == 0 and nodes[THRUST] < 0.011
    elif tick == 777:
        assert isclose(nodes[ray], 0.8034, abs_tol=0.0001)
        assert isclose(nodes[THRUST], 0.8174, abs_tol=0.0001)
    elif tick == 789:
        assert [789, "eat", 1, 813, 595] in w.events
    elif tick == 2159:
        assert (a["b"][EATEN], a["b"][FED]) == (6, 4) and state[PROG] > 1
assert 1007 in w.inspect(813)["children"]
assert w.inspect(1007)["edges"] == w.inspect(813)["edges"]
assert w.added == w.rescues == 0
```

## 5. 计算、传输和持久化

- **CPU 与 GPU**。Numba 负责 CPU 数值内核。自动模式在初始总数达到 1,000 时尝试 CUDA，失败时回退到 CPU。初始总数达到 6,000 时启用大种群计算路径。CUDA 负责射线与网络推理，在大种群路径且当前数量达到 30,000 时还可筛选碰撞候选。最终接触结算仍由 CPU 顺序处理，避免同一猎物被重复认领。见 [加速器](genesis/cuda.py)、[CUDA 内核](genesis/cuda.cu)。
- **控制与观察**。浏览器用 `POST /api` 改变世界，用 `/ws` 主动请求最新画面。响应为 4 字节小端长度、补齐至 4 字节的 JSON 元数据、每个存活个体 48 字节的绘图记录。10 万个体的记录区约 4.8 MB。选中某一 ID 才附带它的神经图和家族详情。见 [打包](genesis/server.py#L133)、[浏览器拉取](web/app.js#L47)、[绘制](web/renderer.js#L70)。
- **渲染与回放**。WebGL 2 使用实例化绘制，缺少 WebGL 时回退至 Canvas 2D。浏览器保留有界的画面回放缓存。要从过去的状态继续演化，需加载世界快照。见 [回放控制](web/app.js#L317)。
- **保存与复现**。`storage.py` 将个体数组、激活值、随机数状态、谱系和近期记录写入 [NPZ 快照](genesis/storage.py#L51)，通过临时文件和原子替换保存。[SQLite](genesis/storage.py#L201) 按实验和物理步记录逐秒统计，供曲线比较与 CSV 导出使用。默认存档在 `%LOCALAPPDATA%\GenesisLab\data`，可用 `--home` 隔离实验。

## 6. 实验与项目扩展

| 想研究或修改什么 | 优先看哪里 |
|---|---|
| 能量、捕食、消化、分裂阈值 | [kernels.py](genesis/kernels.py) 与 [model.py](genesis/model.py) |
| 感知与神经网络 | [kernels.py](genesis/kernels.py)、[cuda.cu](genesis/cuda.cu)、[网络图](web/charts.js)。变更输入输出布局时需要同步 CPU、GPU、存档和显示端 |
| 突变与遗传 | [evolution.py](genesis/evolution.py)、[World.split 与 split_batch](genesis/world.py#L314) |
| 群体信号是否有用 | [局部通信对照](tools/signals.py)、[预警任务](genesis/alarm.py)、[权重训练](tools/train_alarm.py)。预警任务预设了角色分工 |
| 单独设计实验而不影响主世界 | [教学场景](genesis/lessons.py)、[命令行实验入口](genesis/__main__.py#L50)、[长期实验](tools/endurance.py) |
| 比较参考视频 | [观测提取](tools/reference_curve.py)、[参数搜索](tools/fit_video.py)、[条件采样](tools/condition.py)、[报告](reports/alignment.html)、[本轮对照](web/alignment.js) |

视频校准发生在离线阶段。三个预设保存在 [video.json](genesis/video.json)，其中 `trace` 还固定了 24 个通过离线筛选的随机子流。仿真按累计出生数每 64 次检查切换条件。引擎不读取目标数量或参考曲线。浏览器对照面板单独读取测量表，只计算偏差。自由实验可换种子观察其他结局。

