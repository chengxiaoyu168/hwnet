# 部署到 Bittensor 测试网（在你自己的电脑上操作）

下面的命令只用测试币。每笔交易都会先显示费用再问你，输入 `y` 才发送。中途断掉没关系，重新运行同一条命令会接着做，不会重复付费。

助记词、密码和 `~/.bittensor` 文件夹不要发给任何人，也不要截图。

## 1. 安装（一次）

需要 Python 3.10 至 3.14。

```bash
git clone https://github.com/chengxiaoyu168/hwnet.git
cd hwnet
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. 查看现状（不需要密码）

```bash
python -m hwnet.deploy status --wallet ea-test
```

它会显示余额、注册费用，以及下一个注册名额还要等多久。

## 3. 注册子网、矿工和验证者

```bash
python -m hwnet.deploy up --wallet ea-test
```

1. 自动新建 5 个 hotkey：`hw-owner`、`hw-validator` 和 3 个矿工。旧的 `arena-*` hotkey 和 SN712 不会被改动。
2. 注册新子网，最多付 1.5 个测试 TAO。名额没到时会自动等待，**窗口不要关，电脑不要休眠**。
3. 启动子网、注册 4 个节点、给验证者质押 10 个测试 TAO。

全网大约每 2.4 小时只有一个名额，可能被别人抢先。看到 `Not registered` 时再运行一次即可。

名额要等时可以用 `caffeinate -i` 防止 Mac 休眠：

```bash
caffeinate -i python -m hwnet.deploy up --wallet ea-test
```

这 5 个 hotkey 没有设密码，因为节点要无人值守运行。它们只用于测试网，你的测试币仍由有密码的 coldkey 保管。

## 4. 运行矿工和验证者

```bash
caffeinate -i python -m hwnet.deploy run --wallet ea-test
```

验证者要先拿到许可，最多等 72 分钟。之后每 72 分钟考核一轮并提交权重。按 `Ctrl+C` 停止。

不想一直开着电脑，可以[把节点搬到云服务器](server.zh.md)。

## 5. 从链上读回证据

第一次提交权重后约 72 分钟，运行：

```bash
python -m hwnet.deploy proof
```

结果存成 `deploy/proof-编号-区块.json`，里面只有公开信息，可以发给我核对。

## 6. 可选：让一个矿工真正收到奖励

子网所有者的 coldkey 名下的矿工，奖励会被链自动销毁。用另一个钱包注册矿工，就能收到 alpha：

```bash
python -m hwnet.deploy add-miner --wallet ea-test --miner-wallet ea-miner
```

1. 新建钱包 `ea-miner` 和矿工 `hw-miner-4`。这个钱包只用于测试网，不设密码，也不显示助记词，免得复制终端内容时泄露。钱包文件只存在你的电脑上。
2. 从 `ea-test` 转约 0.1 个测试 TAO 过去，用来付注册费和手续费。
3. 注册矿工。两笔交易都会先问你。

完成后，在运行节点的窗口按 `Ctrl+C`，重新运行第 4 步的命令，第 4 个矿工才会启动。约 1 到 2.5 小时后结算，运行 `proof` 能看到它的 `alpha` 大于 0。它和 `hw-miner-1` 水平相同，两者大致平分那 15%。

## 常见报错

**`CERTIFICATE_VERIFY_FAILED`**：从 python.org 安装的 Mac 版 Python 没有根证书。新版代码会自动处理，先运行 `git pull`。仍然报错时，运行下面的命令再重试：

```bash
export SSL_CERT_FILE=$(python -m certifi)
```

**`requires python-socks`**：电脑开着 SOCKS 代理（多半是代理软件）。先运行 `git pull`，再运行 `pip install -r requirements.txt`，它会装上缺的组件。

**`Connection dropped`**：连接中断，常见原因是运行途中开关或切换了代理。程序会在 2 分钟后自动重连。运行期间尽量不要切换代理节点。

**`Not registered`**：名额可能被别人抢先了。运行 `status` 看下一个名额，再运行 `up`。

**权重已公开，但 `incentive` 一直是 0**：链按质押量的多数来结算奖励。`hw-owner` 持有子网的大部分质押（12 月 23 日在 757 上约占 95%），它不提交权重，奖励就发不出来。新版 `run` 会让 `hw-owner` 也当验证者，独立出题、独立打分。用 `Ctrl+C` 停掉旧窗口，运行 `git pull`，再运行 `run`。

**`incentive` 有数值，矿工的 alpha 却是 0**：正常。子网所有者的 coldkey 名下的矿工，奖励会被链自动销毁。矿工用自己的 coldkey 注册才会真正收到 alpha，做法见第 6 步。

## 要如实说明的地方

- 3 个矿工和验证者都在同一台电脑上，由同一个人运行（`hw-miner-4` 只是换了一个钱包，不是外部矿工），矿工是不同水平的程序，不是真人。
- 还没有人做过标准小板，所以先开启启动模式（`--bootstrap`）：只发诊断题的 15%，其余 85% 销毁。
- 注册步骤在本地链上走的是替代通道，因为本地链没有 MEV Shield。真实的注册通道和加密提交权重，第一次使用就是在测试网上。
