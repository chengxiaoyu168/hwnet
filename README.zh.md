# 硬件工程师接单子网（暂名 hwnet）

客户带着设计和物料清单来，矿工（硬件工程师）把它做成实物，验证者持续考核矿工是否真的会做。

**[路演 PPT](docs/pitch-deck.pdf)**（英文 PDF，15 页）。图中的电路板是渲染图，不是实物照片。

**现状（2026-12-22）**：整个流程已能在本地私有链上跑通。子网已在 Bittensor 测试网注册，**NetUID 757**（区块 8716551），第一轮考核的权重已可从[链上读回](evidence/README.md)。步骤见[测试网部署](docs/testnet.zh.md)。

## 运行

需要 Python 3.10 至 3.14 和 Node 22。已在 Linux 的 Python 3.11、3.12、3.13 上测试，macOS 还没有试过。

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
bash scripts/setup-local.sh   # 安装本地链，使用官方 Subtensor v501 运行时
python scripts/demo.py        # 完整流程，约 80 秒
python -m pytest -q           # 单元测试，约 10 秒
```

演示会注册子网、3 个矿工和 1 个验证者，走完 2 笔订单（其中 1 笔进入评审），按订单燃烧 alpha，考核矿工，写入权重，再由第三方程序复核全部结果。

## 哪些是真的，哪些是模拟

- **真的**：链的运行时、注册、燃烧、权重和共识，签名通信，出题和判分，订单状态和账目，评审抽人和加密投票，复核程序。
- **模拟**：资金、快递、评审员的意见、标准小板的测试数据。演示里的 3 个矿工是程序，不是真人。
- **还没做**：网页、采购 Agent、设备固件、评审上诉、物料损坏赔偿。

所有比例和金额都在 `hwnet/config.py`，平台抽成是其中的 `fee_bps`（500 表示 5%）。

机制细节、已知弱点和文件说明见 [英文 README](README.md)，标准小板见 [物料清单和接线](docs/standard-build.zh.md)。
