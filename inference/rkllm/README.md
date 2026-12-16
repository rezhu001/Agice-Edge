# RK3588 本地文本推理

在板端以普通用户运行。环境为 Debian 12 ARM64、RKNPU 0.9.8、GCC 12。脚本使用 Rockchip 官方 [RKLLM 1.3.1](https://github.com/airockchip/rknn-llm/tree/f7390530443bf84f0394255a449d7cbe81e69d1c) 与社区转换的 [Qwen3.5 0.8B RK3588 W8A8](https://huggingface.co/HanzoHuang/Qwen3.5-0.8B-RKLLM/tree/0bbd649860996d8d84424a3df1dd2f9c5c59f537/v1.3.1-8k/RK3588)。模型校验值取自同一版本的 [SHA256SUMS](https://huggingface.co/HanzoHuang/Qwen3.5-0.8B-RKLLM/blob/0bbd649860996d8d84424a3df1dd2f9c5c59f537/v1.3.1-8k/SHA256SUMS)。

## 复现

在独立目录内准备本目录的脚本、C 源文件和 sdk.sha256。下载需要约 1.31 GB 网络流量，使用 curl、sha256sum 和 gcc。下载后无需联网、sudo 或更改系统库。下载失败可重试，若校验不符，先核对来源，再移走有问题的已有副本。

```sh
sh fetch.sh
sh build.sh
sh smoke.sh
```

若板子无法访问模型仓库，可在能联网的 Linux 工作站执行 fetch.sh，再把 librkllmrt.so、rkllm.h、qwen-0.8b.rkllm 和本目录源码拷到板端，在板端执行 build.sh 和 smoke.sh。仅使用此处固定的文件名和版本。运行库按程序所在目录加载，官方头文件中的 C++ cstdint 由本例 C11 头文件提供等效声明。

## 单次推理

```sh
./rkllm_cli ./qwen-0.8b.rkllm '请用一句话解释 NPU 的用途。'
```

不传提示词时从标准输入读取一行。默认关闭思考，限制上下文 4096 token、最多生成 96 token。该命令只发起一次文本生成，不开放网络端口，不执行模型输出。smoke.sh 先校验文件并试算 17 + 25，人工核对是否回答 42。单次输出与耗时只证明该次推理的情况。
