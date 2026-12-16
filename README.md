# Agice Edge

第一台节点 edge-01 是 Radxa ROCK 5B，运行 Debian 12.6。5B 常驻运行模型、WebUI 和监控。WSL2 用于开发、评测、备份和 SSH 管理。Android 投屏工程留在 Agice-5B。

## 从 Windows 开始使用

| 本机入口 | 用途 | 5B 本地端口 |
| --- | --- | --- |
| [Open WebUI](http://127.0.0.1:13000/) | 首次由本人创建本地管理员。默认 Qwen3.5 2B，可切到 4B。创建后关闭普通注册 | 3000 |
| [节点看板](http://127.0.0.1:18787/) | CPU、内存、磁盘、温度、双模型健康及近一小时曲线 | 8787 |
| [llama.cpp 轻量聊天](http://127.0.0.1:18085/) | 直接试 2B，兼容接口在同一地址的 `/v1` 下 | 8080 |

这些链接依赖 Windows 本机的 SSH 隧道。网页已能打开时跳过此步。断开后在 WSL2 运行下面两行，保留终端。按 Ctrl+C 断开隧道，板上的服务会继续运行。

```bash
cd ~/projects/Agice-Edge
./scripts/connect
```

有线链路中断时可用 `EDGE_HOST=edge-01-wifi ./scripts/connect`。同一时间只启动一条隧道。4B 的 8084 端口供板端 WebUI 和评测调用。所有新增 HTTP 服务只监听 5B 的 127.0.0.1，隧道只监听 Windows 的 127.0.0.1。本机用户能直接访问未设密码的轻量模型接口与看板。不要将这些端口转发给局域网或公网。

## 用自然语言查板卡

另开 WSL2 终端，查询不依赖网页和隧道。

```bash
cd ~/projects/Agice-Edge
./scripts/verify-node
./scripts/ask-node '这台 5B 还剩多少磁盘和内存？'
./scripts/ask-node '过去十分钟 CPU 峰值是多少？'
```

`ask-node` 经 SSH 标准输入传问题，2B 只能选择当前状态、十分钟统计、拒绝三种结果。程序固定访问看板的两个只读接口，用实际采样算峰值。没有执行命令、修改文件、控制设备的工具。页面聊天与此助手分开，不能在普通聊天里直接读取设备。将来 AstrBot 可以把经过身份校验的问题发送给同一入口，之后再决定哪些操作需要人工批准。

## 运行 NPU 示例

```bash
./scripts/edge-ssh 'cd ~/agice-edge/rkllm && sh smoke.sh'
./scripts/edge-ssh 'cd ~/agice-edge/rkllm && ./rkllm_cli ./qwen-0.8b.rkllm "请用一句话解释 NPU 的用途。"'
./scripts/edge-ssh 'cd ~/agice-edge/rknn && python3 -B smoke.py'
```

RKLLM 使用 0.8B 文本模型，RKNN 使用 ResNet-18 分类。二者按需运行，无新增网络监听。网页两个模型都使用 CPU。结果、适用范围和复现步骤见[部署与验收](docs/deployment.md)。

## 管理与自测

```bash
./scripts/check-node
./scripts/check-node edge-01-wifi
./scripts/check-node edge-01 --online
python3 -B -m unittest discover -s tests -v
./scripts/edge-ssh 'cd ~/agice-edge/monitor && PYTHONPATH=deps python3 -B -m unittest -v test_node_api'
./scripts/eval-node 2b --structured
./scripts/eval-node 4b
```

`check-node` 默认只读盘点。加 `--online` 会额外请求 Debian、K3s、Docker Hub 和 GHCR 入口，401 仅说明对方要求认证。输出包含内网信息，分享前脱敏。评测会向选定模型发送 12 道内置题，省略 `--structured` 为普通输出，两个模式评分规则相同。

SSH 使用本机忽略提交的 `.local/ssh_config.windows`、`.local/known_hosts` 和 Windows 已有密钥。原生 Linux 默认使用系统 SSH 配置。首次使用时在可信的板端控制台执行 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`，与管理机的 `ssh-keygen -lf .local/known_hosts` 比对。遇到指纹变化先核实设备身份。请勿提交凭据、备份、实际主机清单或模型权重。

[部署前盘点](docs/first-node.md)保留首次观察，当前状态及仍需验证的内容以[部署与验收](docs/deployment.md)为准。

贡献代码时请遵循[提交规范](docs/commit-convention.md)。
