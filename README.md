# 面向消费者的 AI 陪伴产品原型

C++ 主框架见 [C++ 开发指引](docs/development/cpp-runtime.md)：摄像头接入、TensorRT/ONNX 推理、状态事件、SQLite 和本地 Context API。Python 原型保留用于数据采集和模型准备。

我们的目标是做一个普通消费者容易上手、能在日常生活中提供陪伴或实际帮助的 AI 产品。当前优先验证“真实猫咪状态驱动桌宠”的消费者体验；Jetson 上的视觉 Context Engine 是研发底座，不是最终要消费者购买的开发平台。

> 产品目标：让 AI 自然融入生活，帮人更轻松地关心和照顾重要的人与事。

无需板子即可开发状态核心，见 [本地开发与回放](docs/development/local-development.md)。

## 局域网控制台

接上显示器后，在 Jetson 的 Ubuntu 桌面终端进入项目根目录，可直接使用以下命令。

| 命令 | 用途 |
| --- | --- |
| `./scripts/jetson-desktop.sh panel` | 在默认浏览器打开已运行的控制台 |
| `./scripts/jetson-desktop.sh key` | 查看控制台部署时保存的口令 |
| `./scripts/jetson-desktop.sh csi [规格]` | 打开原始 CSI 画面，默认 720p30 |
| `./scripts/jetson-desktop.sh replay` | 启动模拟回放，在浏览器打开 `http://127.0.0.1:8091/` |

原始 CSI 预览前请先停止实时观察。需要同时看画面和运行检测时，在控制台选择「启动观察 → 打开实时画面」。

IMX219 可用 `./scripts/jetson-desktop.sh csi menu` 按编号选择规格，或用 `csi list` 查看规格名。也可以直接运行 `./scripts/jetson-desktop.sh csi 1080p30`。按 Ctrl+C 结束当前预览，再选下一组规格。设置只用于 HDMI 本地预览。

在项目根目录启动。浏览器可控制 CSI 实时观察和模拟回放，并打开各自的桌宠看板。

```bash
python3 scripts/control_panel.py --bind 0.0.0.0
```

按终端提示设置控制口令，然后在同一局域网打开 `http://<Jetson 的局域网 IP>:8092/`。查看状态和看板无需口令，启动、停止和查看实时画面需要口令。实时观察启动后，点击「打开实时画面」即可在面板内查看摄像头。预览复用检测进程采集的画面，只在内存里保留最新帧，关闭预览不影响检测。此入口使用 HTTP，请在可信的家庭网络内使用。

实时观察默认使用 `build/coco-context`、CSI 和根目录的 `yolov8n_raw.engine`。可用 `--model` 和 `--gallery` 指定模型和身份库。已配置小米视频桥接时，可用 `--source rtsp://127.0.0.1:8554/xiaomi_living_room` 选择视频源。模型与构建方法见 [C++ 开发指引](docs/development/cpp-runtime.md)。

模拟回放使用 `build/coco-poc` 或 `build/local/coco-poc`；后者可由 `scripts/build_local.sh` 构建。两个 C++ API 仍使用本机端口 8090 和 8091。控制台只停止由自己启动的进程；退出控制台时，这些进程也会停止。日志在 `data/control-live.log` 和 `data/control-replay.log`。


## 板端算法快捷命令

在 Jetson 的项目目录运行。用 CSI 的命令一次只运行一个，开始前先停止网页里的「摄像头观察」和 HDMI 原始预览。

| 命令 | 用途 |
| --- | --- |
| `./scripts/jetson-desktop.sh detect` | 在前台启动 C++ 人/猫检测、跟踪和状态记录，默认 CSI + TensorRT。有 `data/gallery.json` 时加载身份库。用 Ctrl+C 停止。 |
| `./scripts/jetson-desktop.sh status` / `./scripts/jetson-desktop.sh events` | 从已运行的识别服务读取当前状态或最近事件（JSON），默认查询本机 8090。 |
| `./scripts/jetson-desktop.sh infer --track` | 在 HDMI 桌面显示人物、猫咪和其他 COCO 目标的检测框。默认用 CSI 和 `yolov8n.pt`。 |
| `./scripts/jetson-desktop.sh infer --people-and-cats --track --gesture` | 在上述画面中增加手部关键点和基础手势识别。支持正立手掌、握拳、V 字和食指伸出。Jetson Python 3.10 使用 `mediapipe==0.10.18`；保留系统自带的 OpenCV。 |
| `./scripts/jetson-desktop.sh enroll --name coco` | 为 Coco 采集身份样本，默认写入 `data/enrollment`。 |
| `./scripts/jetson-desktop.sh gallery` | 从采集样本重新生成 `data/gallery.json`，重启识别后生效。 |

C++ 可追加 `--seconds 30` 限定时长，或用 `--source`、`--model` 指定输入和模型。Python 命令优先使用 `~/venvs/pet-edge`，也可通过 `COCO_PYTHON` 指定解释器。

## 当前阶段

项目正在从摄像头/宠物感知实验走向消费者产品验证。首个候选场景是上班时通过低打扰桌宠感受家中猫咪状态；访谈和家庭试用尚未完成，因此需求和付费意愿仍待验证。Jetson 开发板仅用于原型，普通用户最终不应接触命令行或开发板配置。

已经验证：

- Jetson Orin Nano、JetPack 6.2.1、TensorRT 10.3。
- CSI 摄像头通过 `nvarguscamerasrc` 稳定输出 1280×720。
- OpenCV GStreamer、PyTorch CUDA 和 Ultralytics 推理可用。
- 猫咪 YOLO 检测、ByteTrack、身份采集/匹配实验、SQLite WAL 和本地 HTTP API 基础链路。
- 本地 Git/GitHub 与 Jetson 自动同步开发流程。

当前下一步：

- 访谈目标养猫人，验证真实需求和桌宠同步带来的增量价值。
- 复用现有猫咪检测链路，完成活动/休息/不可见/离线与当天时间线的消费者原型。
- 把首次设置、隐私、状态可信和第二周持续使用作为验收重点。

尚未完成：

- 消费者访谈、家庭试用和真实付费验证。
- 面向普通用户的独立安装、摄像头兼容、自动恢复与产品级安全。
- 手机端、远程访问和最终计算硬件方案。

## 产品边界

首个猫咪桌宠原型只处理可观察、可验证的状态：

- 猫咪活动中。
- 猫咪休息中（不宣称精确睡眠识别）。
- 摄像头在线但暂时看不到猫。
- 摄像头/推理服务离线或状态过期。
- 时间线只统计有效观察区间；unknown 与离线不伪装成宠物活动。

产品不做疾病、情绪或健康诊断。原始视频默认不保存，状态和观察时间需要明确呈现。

## 目标数据流

```text
CSI / USB Camera
        ↓
Capture + Cat Detection/Tracking
        ↓ PetObservation
Temporal Pet State + Events
        ↓
SQLite Timeline
        ↓
Local API
        ↓
Desktop / Phone Companion
```

目标输出示例：

```json
{
  "pet_state": {"value": "resting", "confidence": 0.82},
  "observed_at": "2026-10-04T10:30:00+08:00",
  "source_health": "online",
  "freshness_seconds": 2.4
}
```

## 开发方向

消费者产品按以下顺序推进：

1. 消费者问题访谈和竞品概念测试。
2. 真实猫咪活动状态同步桌宠原型。
3. 家庭试用：独立设置、状态准确度、低打扰和第二周使用。
4. 真实付款/订金验证。
5. 需求成立后，再扩展设备兼容、手机端和更多生活场景。

## 文档

- [文档导航](docs/README.md)
- [本地知识库入口](docs/knowledge-base/README.md)
- [方向调研与创业决策](docs/strategy-research-2026-10.md)
- [消费者产品开发路线](docs/consumer-development-roadmap.md)
- [消费者问题访谈指南](docs/consumer-discovery-guide.md)
- [真实宠物状态桌宠候选 MVP](docs/mvp-spec-single-cat.md)
- [Physical Context 数据契约 v1](docs/context-contract-v1.md)
- [消费者 AI 陪伴产品方向](docs/product-direction-physical-context-engine.md)

## 仓库结构

```text
.
├── apps/                 # 可执行程序入口
├── include/coco/         # 分模块公开头文件
├── src/                  # C++ 各层实现
├── tests/                # 单元与模块集成测试
├── cmake/                # 构建配置和编译选项
├── scripts/              # 开发、验证和模型工具
├── prototypes/python/    # 原有 Python 实验与采集工具
├── docs/                 # 产品、架构与开发指引
└── .github/workflows/    # 持续集成
```

桌面人体 Pose 文档作为可复用技术实验保留；小米摄像头与 Home Memory 继续作为后续选项，不进入首个消费者验证周期。

工程分层和开发规则见 [工程结构](docs/development/project-layout.md) 与 [贡献指引](CONTRIBUTING.md)。

## 当前开发环境

板端已确认环境：

```text
NVIDIA Jetson Orin Nano Developer Kit
Jetson Linux R36.4.4
JetPack 6.2.1
TensorRT 10.3
Python 3.10
OpenCV 4.8.0 with GStreamer
PyTorch 2.8.0 with CUDA
Ultralytics 8.4.144
```

模型、TensorRT engine、视频和本地数据不提交到 Git。

## 历史实验运行

现有宠物检测与本地 Memory API 仍可运行，用于回归底层能力；它们不是当前产品演示入口。使用前请阅读历史文档并确认模型、gallery 和数据库路径。

## 许可证与隐私

第三方模型与组件需分别检查许可证。持续视频默认只在 Jetson 本地处理；持久化数据优先使用低维状态、事件和聚合指标。

- [单猫四态 POC 运行与验收](docs/development/pet-poc.md)
