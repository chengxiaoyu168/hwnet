# 硬件工程师接单子网（暂名 hwnet）

客户带着设计和物料清单来，矿工（硬件工程师）把它做成实物，验证者持续考核矿工是否真的会做。

**[演示视频](https://chengxiaoyu168.github.io/hwnet/)**（3 分 47 秒，英文旁白和字幕）。片中的资金、快递、评审员和电路板结果是模拟的。

**[路演 PPT](docs/pitch-deck.pdf)**（英文 PDF，15 页）。图中的电路板是渲染图，不是实物照片。

**现状（2026-12-23）**：整个流程已能在本地私有链上跑通。子网已在 Bittensor 测试网注册，**NetUID 757**（区块 8716551），验证者已在链上提交权重，链结算出的[奖励比例与权重一致](evidence/README.md)。用独立钱包注册的矿工在第一次结算时收到了 11.26 alpha。目前节点都由我们自己运行，还没有外部工程师加入。步骤见[测试网部署](docs/testnet.zh.md)。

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

## 接单平台网页

```bash
python -m web                 # 然后在浏览器打开 http://localhost:8000
```

可以发布设计、筛选工程师或自动派单，并把一笔订单从报价、托管、物料、提交成果、返工、评审、交付一直走到回执。页面右上角可以切换客户、工程师、评审员三种身份，也可以切换中英文。不需要钱包，也不需要本地链。说明见 [web/README.md](web/README.md)。

不想安装，可以直接**[打开网页](https://chengxiaoyu168.github.io/hwnet/app/)**。硬件工程师可以**[试用约 20 分钟](https://chengxiaoyu168.github.io/hwnet/try/)**，做的就是考核矿工的那套题。

## 哪些是真的，哪些是模拟

- **真的**：链的运行时、注册、燃烧、权重和共识，签名通信，出题和判分，订单状态和账目，评审抽人和加密投票，复核程序。
- **模拟**：资金、快递、评审员的意见、网页上的工程师和客户、标准小板的测试数据。演示里的 3 个矿工是程序，不是真人。
- **采购 Agent**：按物料清单匹配 Digi-Key 料号并填好购物车。目前只认识 33 种物料，价格是带日期的快照，平台下单为模拟。
- **还没做**：设备固件、评审上诉、物料损坏赔偿。

所有比例和金额都在 `hwnet/config.py`，平台抽成是其中的 `fee_bps`（500 表示 5%）。

机制细节、已知弱点和文件说明见 [英文 README](README.md)，标准小板见 [物料清单和接线](docs/standard-build.zh.md)。
