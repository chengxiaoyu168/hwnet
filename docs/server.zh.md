# 把测试网节点搬到云服务器

搬过去以后，子网不再依赖你的 Mac，关机、休眠、换代理都不影响。想搬回来也只要一条命令。

助记词、密码和 `~/.bittensor` 文件夹不要发给任何人。服务器网站也不会需要它们。

## 服务器上放什么

| | 内容 | 放到服务器？ |
|---|---|---|
| coldkey 私钥 | `ea-test` 和 `ea-miner` 的，能转走测试币 | **不放**，只留在你的 Mac 上 |
| hotkey | 6 个节点的签名钥匙，只能考核、提交权重 | 放 |
| 公开地址、考核进度 | 本来就能公开的地址，和每轮的记录 | 放 |

服务器万一被入侵，对方能冒充节点乱打分，但转不走币，也解不了质押。你可以用 Mac 上的 coldkey 换掉 hotkey。

## 1. 准备（在 Mac 上，约 5 分钟）

打开终端，进入项目文件夹，更新代码并生成登录服务器用的钥匙。正在运行的节点先不用停。

```bash
cd ~/hwnet
git pull
bash scripts/cloud.sh key
```

如果提示找不到 `~/hwnet`，把它换成你放代码的位置。最后一条命令会显示一行 `ssh-ed25519` 开头的公钥，并自动复制好。这一行可以公开。

## 2. 租服务器

要求：**Ubuntu 24.04、2 GB 内存、1 核、带 IPv4 地址，机房在中国大陆以外**。6 个节点实测共用约 0.5 GB 内存，处理器几乎空闲。

推荐 [Vultr](https://www.vultr.com/) 的 Regular Performance，1 核 2 GB，每月 10 美元，按小时计费，可以用支付宝（价格 2026-12-22 核对）。

1. 注册并验证邮箱，在 **Billing** 里选 **Alipay** 充值。
2. 点 **Deploy**，类型选 **Shared CPU / Cloud Compute**，地点选 **Tokyo** 或 **Singapore**。
3. 套餐选 **Regular Performance**，1 vCPU、2 GB、每月 10 美元。
4. 系统选 **Ubuntu 24.04 LTS x64**。
5. **SSH Keys** 里点添加，把第 1 步复制的公钥粘贴进去，保存并**选中它**。
6. **Automatic Backups** 默认是开的，要另外收费，可以关掉。
7. 点 **Deploy**，等状态变成 Running，复制它的 **IP 地址**。

## 3. 安装（约 3 分钟）

把 `服务器IP` 换成刚才复制的地址：

```bash
bash scripts/cloud.sh setup 服务器IP
```

看到 `The server is ready.` 就好了。中途断开时，重新运行同一条命令即可。

连不上时，脚本会自动改走 Mac 系统设置里的 SOCKS 代理。也可以手动指定，端口按你的代理软件改：

```bash
PROXY=127.0.0.1:7890 bash scripts/cloud.sh setup 服务器IP
```

## 4. 切换

**先停 Mac，再开服务器。** 两边同时跑，会用同一套钥匙重复提交，互相打乱。

1. 在 Mac 上运行节点的那个窗口按 `Ctrl+C`。最好等它刚打印出一行带 `"weights"` 的结果后再按，这样不会浪费一轮。
2. 运行：

```bash
bash scripts/cloud.sh move 服务器IP
```

它会先检查 Mac 上的节点确实停了，列出要复制的内容，等你输入 `y`。完成后，Mac 上的 `run` 会拒绝启动，防止误开第二份。

切换后约 20 分钟内出现 `round failed, trying again in 2 minutes` 是正常的：链限制了两次提交权重的间隔，程序会自己重试。

## 5. 以后怎么看

```bash
bash scripts/cloud.sh status 服务器IP   # 是否在运行，上一轮是多久以前
bash scripts/cloud.sh logs 服务器IP     # 实时输出；按 Ctrl+C 只是关掉查看，节点不会停
python -m hwnet.deploy proof           # 从链上读权重和奖励，在 Mac 上运行
```

最后一条要先运行 `source .venv/bin/activate`，和以前一样。

正常情况下 `last round` 不超过 90 分钟。服务器重启、节点退出时会自动重开；连续 3 小时没有完成一轮考核，也会自动重启。

代码更新后，再运行一次 `setup` 就会更新服务器。

## 6. 搬回 Mac，或退租

```bash
bash scripts/cloud.sh back 服务器IP
```

它会停掉服务器上的节点，把考核进度带回来。之后在 Mac 上可以照旧运行 `run`。

**比赛结束后记得退租：** 先运行 `back`，再到 Vultr 点 **Destroy**。只点 Stop 仍会继续收费。

## 常见问题

**`Cannot log in ... timed out` 或 `refused`**：新服务器刚开机要等一两分钟。仍然不行，多半是这个 IP 在国内连不上，用上面的 `PROXY=` 再试，或者把服务器 Destroy 掉，换个地点重开一台。

**`Permission denied (publickey)`**：开服务器时没有选中 SSH 钥匙。Destroy 后重开一台，在第 2 步的第 5 小步选中它。

**`The nodes still run on this computer`**：Mac 上还有节点在跑。找到那个窗口按 `Ctrl+C`。

**服务器丢了，没法运行 `back`**：先确认它已经 Destroy，再删掉 `deploy/running-on-server` 这个文件，Mac 就能重新运行。
