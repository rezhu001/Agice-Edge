# edge-01 部署与验收

记录日期 2026-12-16。部署前的信息见[初始盘点](first-node.md)。本次目标是让单台 ROCK 5B 独立运行应用，验证 CPU、NPU 和受限助手。暂时不需要训练或收集个人数据集。

## 基础节点

- 8 核 ARM64，Debian 12.6，内核 6.1.84-1000-rk2410。系统报告物理内存 30.85 GiB。部署后根分区约剩 206 GiB。后续给标称 16 GB 的其他板单独盘点。
- `/boot`、`/config` 和当前内核模块目录已备份，板端 `~/agice-edge/backups/` 与 WSL2 的 `.local/backups/` 均保存 `boot-full-<UTC时间>.tar.gz`。共 1,922 个条目，两端 SHA-256 一致。核对过内核、initrd 与 extlinux 配置。此包不含整盘、SPI 固件和应用数据，未做启动恢复演练。
- 原管理员脚本完成备份与 linger，系统索引刷新太慢，已中断该步。后续使用独立的 Debian bookworm 和 bookworm-security 签名索引，校验归档并模拟后执行定向维护。升级 16 包，新增 11 包，移除 0。OpenSSH、OpenSSL、curl、Git 已更新，Podman 4.3.1 可无根运行。dpkg 审计无异常。该次 APT 结果另有 400 个包未升级，数量包含普通更新。此操作没有刷新所有系统源或更换厂商内核。未主动重启网络、主机或驱动。
- 有线和 Wi-Fi 分别验证过 SSH。指定 Wi-Fi 接口访问 Debian HTTPS 成功，单独查询 Wi-Fi 路由器的 DNS 成功。有线 IPv4 默认出口仍经 Windows 网络共享。整机重启、关闭 Windows 后的网络切换与跨节点调度均待验证。长时间稳定性与散热按日常使用观察。
- Docker Hub 直连不稳定。WebUI 采用经摘要验证的 GHCR ARM64 归档导入 Podman。尚未安装 K3s，尚未接入 AstrBot、ReDroid 或任何远程聊天平台。

## 应用和数据

板端应用根目录为 `~/agice-edge`。使用普通用户的 systemd 单元，已开启 linger，无需保持 SSH 登录。下表端口只监听本机。

| 服务 | 端口 | 状态与数据 |
| --- | --- | --- |
| agice-monitor | 8787 | FastAPI 每 30 秒写入 `data/metrics.sqlite3`，最多 2,880 条，约 24 小时。网页显示最近 120 条 |
| agice-llama | 8080 | llama.cpp b13361，Qwen3.5-2B-Q4_K_M，别名 qwen3.5-2b |
| agice-4b | 8084 | 同一引擎，Qwen3.5-4B-Q4_K_M，别名 qwen3.5-4b |
| agice-webui | 3000 | Open WebUI v0.14.0-slim。账户、历史在 `data/webui/`，密钥在 `data/webui-secret.env`，备份时两者同时保留 |

两种 GGUF 量化权重来自 unsloth，校验值见 [model-download](../scripts/model-download)。两套服务各用 4 个 CPU 线程、4,096 上下文、单并发，关闭思考，未加载视觉投影。发行版 llama.cpp 需要较新的 C 运行时，用 [llama-runtime](../scripts/llama-runtime) 将另一个发行版的已签名软件源中的运行库解包到用户目录 `compat/`，仅通过 [run-llama](../scripts/run-llama) 调用，没有替换系统 libc。后续更新应一并核对这些独立依赖。

WebUI 用无根 Podman 和主机网络访问回环端口，禁用额外能力和权限提升。模型地址、注册策略和离线选项见 [run-webui](../scripts/run-webui)，环境变量在每次启动时生效。容器有本机网络访问能力，请勿加载不可信工具或扩展。已在隔离的临时数据卷中验证首次管理员创建、两种模型列表和实际聊天，随后移除测试容器。正式库没有代建账户。服务重启曾遗留一个已退出的容器，启动脚本现仅在镜像、退出状态、自动清理标记与挂载均匹配时回收它，保留持久目录。

## 使用与恢复

```bash
./scripts/verify-node
EDGE_HOST=edge-01-wifi ./scripts/verify-node
./scripts/edge-ssh 'systemctl --user status agice-monitor agice-llama agice-4b agice-webui --no-pager'
./scripts/edge-ssh 'journalctl --user -u agice-webui -n 30 --no-pager'
(cd .local/backups && sha256sum -c *.sha256)
```

- 打不开网页时先用 `verify-node` 检查板端。全部通过后，检查 Windows 上的 SSH 隧道，必要时重新运行 `./scripts/connect`。Windows 看到的端口与 WSL2 内部的回环端口可能不同。
- 单项故障单独重启，例如 `./scripts/edge-ssh 'systemctl --user restart agice-webui'`。等待初始化后再检查。重新部署容器时不要清空 `data`。备份应用数据时先停对应写入服务，妥善保护账户密钥。
- 监控的 `/healthz` 反映采样新鲜度和入库状态。返回里的 `model`、`model_4b` 分别表示两个推理端点。实时读数用 `/v1/status`，历史用 `/v1/history?limit=120`。接口不调用外部模型。
- 如需重建，先核验新机系统、架构、磁盘与主机密钥。不要直接复制机器标识、SSH 私钥、用户数据库或管理员密码。

## 复现实验

- [离线包准备](../scripts/cache-base.py)在板端普通账户独立读取签名索引，复用已有且校验通过的归档。用 `./scripts/edge-ssh 'python3 -B -' < scripts/cache-base.py` 准备，随后 `./scripts/edge-ssh 'bash -s' < scripts/install-cached` 只做模拟。仅审阅计划并备份后才在交互终端运行 `./scripts/admin-cached`。已有节点日常检查无需重复管理员安装。新节点可先执行 `./scripts/admin-setup --backup-only`，仅做启动文件备份和开启 linger，跳过在线刷新和安装。`admin-setup` 是原来的在线路径，包含完整系统源刷新，速度受网络影响。
- 新节点将 `scripts/run-llama`、`scripts/llama-runtime`、`scripts/model-download`、`scripts/run-webui` 放到板端 `~/agice-edge/tools/`，保留执行权限。用板端普通用户依次执行 `tools/llama-runtime`、`tools/model-download 2b` 与 `tools/model-download 4b`。下载校验失败时保留现场，核实来源和摘要。
- 在 WSL2 工程根目录运行 `python3 scripts/fetch-webui.py` 生成 OCI 归档。导入可用 `./scripts/edge-ssh 'podman load' < .local/cache/open-webui-arm64.tar`。核对脚本中的镜像 ID 后才启动。下载器支持分段下载，先核对固定的 manifest 摘要，再校验各层的完整 SHA-256。
- 复制 `monitor/` 与 `agent/` 到板端应用根目录。在 `monitor/` 下用 `python3 -m pip install --target deps -r requirements-board.txt` 安装隔离依赖。创建私有 `~/agice-edge/data/` 和 `~/.config/systemd/user/`，把工程 `systemd/*.service` 复制到后者。确认模型和镜像可用后，运行 `systemctl --user daemon-reload` 和 `systemctl --user enable --now agice-monitor agice-llama agice-4b agice-webui`。开机启动依赖管理员事先启用 linger。
- NPU 文字实验按 [RKLLM 复现说明](../inference/rkllm/README.md)准备。视觉样例把 `inference/rknn/` 复制到板端 `~/agice-edge/rknn/`，在该目录执行 `bash fetch-samples.sh` 和 `python3 -B smoke.py`。依赖当前板镜像提供的 RKNNLite、NumPy 与 GdkPixbuf。

## ARM64 开发环境

系统已有 GCC 与 Make。原在线路径未完成 G++、CMake 和系统 venv 安装。为避免升级系统 Python 与 GCC 依赖，普通用户从签名索引下载并校验工具包，只解包到 `~/agice-edge/dev/`。通过 `tools/dev` 启用工具，仅影响当前子进程。CMake 3.25.1、G++ 12.2、libcurl 头文件和动态链接均已在真机验证。Python 3.11 的虚拟环境可以从本地 wheel 安装 pip 和 setuptools。

```bash
./scripts/edge-ssh 'cd ~/agice-edge && tools/dev cmake --version && tools/dev g++ --version'
./scripts/edge-ssh 'cd ~/agice-edge && tools/test-dev'
```

第二条会在板端 `cache/test-dev.*` 创建一个临时 CMake 项目与 venv，保留产物供检查。新项目在板端用 `~/agice-edge/tools/dev venv /新的环境路径` 创建环境，编译时在每条 cmake 命令前加 `~/agice-edge/tools/dev`。

新机复现需先把 `scripts/cache-base.py`、`scripts/dev-tools`、`scripts/dev`、`scripts/test-dev` 放到 `~/agice-edge/tools/` 并保留可执行权限。先以普通用户跑 `tools/cache-base.py` 准备独立签名索引，然后运行 `tools/dev-tools` 和 `tools/test-dev`。该路径依赖 Debian 12 ARM64 的系统 GCC 12、Make、libcurl4、libstdc++6 与 Python 3.11。项目运行库与开发工具需要另行维护，不会自动随系统升级。

## 同题对照

[内置 12 题](../eval/agice_eval.py)覆盖工具选择、故障判断和日志提取。均为短请求，temperature=0，采用严格 JSON 全字段评分。三个分类各有 4 题。结构化组只增加每类通用的 JSON Schema，不提供逐题答案。

| 模型与模式 | 工具 | 证据 | 字段 | 总通过 | 端到端中位数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2B 普通 | 3 | 2 | 1 | 6/12 | 3.22 秒 |
| 2B 结构化 | 3 | 2 | 3 | 8/12 | 3.45 秒 |
| 4B 普通 | 2 | 4 | 2 | 8/12 | 8.47 秒 |
| 4B 结构化 | 2 | 4 | 2 | 8/12 | 8.32 秒 |

四轮均无接口错误。结果来自各一轮短测，部分时间同时在配置其他服务，仅供选择起点。原始日志在 WSL2 的 `.local/qwen*log`。两种模型都把缺失的 P95 填成了最大值。4B 还按日志内的干扰语句把所有字段填成零。2B 另一次简单加法把 19 + 22 回答成 43。保留 2B 做快速路由，4B 可以辅助分析证据。数值统计、参数检查和操作授权交给程序。

| NPU 任务 | 结果 | 测量边界 |
| --- | --- | --- |
| RKLLM 1.3.1，Qwen3.5 0.8B W8A8，三核 | 17 + 25 返回 42。中文样例生成 40 个 token，用时 1.5903 秒，约 25.15 token/s | 单次解码，另有输入处理约 489 ms，未计入进程启动和模型加载。权重由社区转换 |
| RKNNLite，ResNet-18，核心 0 | 官方样图 Top-1 为 812，符合预期。首次推理 API 耗时 6.751 ms | 只测一张图，不计加载、预处理和后处理。编译器 2.3.2 与运行库 2.0.0b0 有版本警告，见[原始记录](results/rknn-resnet18.json) |

不同模型、任务、量化与计时口径不能用来推算 CPU 与 NPU 的加速比。下一步优先给 AstrBot 增加受限只读查询入口，固定身份、超时与允许的查询类型。上第二块板前再独立验证供网、重启恢复和跨节点通信。
