# Relay with Receipts

**v0.2 命令行适配器** · [使用 Codex、Claude Code、Antigravity 和 Gemini CLI](docs/cli.md#中文操作) · [实测结果和限制](docs/validation.md)

[English](README.md) · [示例任务](examples/brief.json) · [MIT](LICENSE)

让一个模型写初稿，另一个模型复核。每次交接都能查到上游交了哪一版、下游收到了什么、何时确认了哪些内容。角色和负责人标签由操作者提供，审批记录不验证个人身份。

适合单机上的小团队或个人，尤其是跨模型写作、研究摘要和质量复核。只用 Python 标准库。生成看板、查询状态和检查文件无需调用模型。

## 一分钟离线体验

在 macOS 或 Linux 上使用 Python 3.9 或更新版本。

```sh
git clone https://github.com/qiyanghong2020/relay-with-receipts.git
cd relay-with-receipts
sh examples/demo.sh
```

示例使用两个固定脚本，在临时目录完成起草、交接和复核。终端最后一行是可在浏览器打开的看板路径。演示中的自动确认仅用于固定样例，真实任务由你核收。

## 自己操作一次

```sh
python3 relay.py init examples/brief.json
python3 relay.py run draft --worker writer -- python3 "$PWD/examples/offline.py"
python3 relay.py status --board
```

状态表依次显示任务、角色、状态、执行者标签、尝试次数、运行编号和文件指纹。此时 draft 已交付，audit 仍在等确认。将下面的 RUN_ID 和 SHA256 替换为实际值。

```sh
cat .relay/RUN_ID/output.txt
python3 relay.py accept draft SHA256 --note "已核对原始需求"
python3 relay.py run audit --worker reviewer -- python3 "$PWD/examples/offline.py"
python3 relay.py history
python3 relay.py status --board
```

打开 `.relay/board.html` 查看最新快照。每次运行的输入、输出和错误日志保存在单独目录。上游文件被改动后，下游无法再领取该版本。

## 接入不同模型

在新目录初始化新计划。将下面的路径设为仓库绝对路径，服务地址和模型名换成实际配置。此例假定你已有兼容 Chat Completions 的服务。密钥按需通过环境变量 RELAY_API_KEY 提供。

```sh
R=/absolute/path/to/relay-with-receipts
python3 "$R/relay.py" init "$R/examples/brief.json"
export RELAY_CHAT_URL=http://127.0.0.1:8000/v1/chat/completions
RELAY_MODEL=model-a python3 "$R/relay.py" run draft --worker model-a -- python3 "$R/examples/chat.py"
# 查看初稿后，按上一节用对应指纹确认再继续。也可以在两次运行之间切换服务地址。
RELAY_MODEL=model-b python3 "$R/relay.py" run audit --worker model-b -- python3 "$R/examples/chat.py"
```

模型会收到任务、已确认的上游文本和反馈。真实请求可能收费，请核对服务地址和发送范围。也可以用自己的命令行工具，按 [英文接口说明](README.md#bring-another-cli) 从标准输入读取 JSON，把最终文本写到标准输出，日志写到标准错误。

要试并行协作，在新目录初始化 [研究摘要示例](examples/research.json)。分别在两个终端运行 extract 和 limitations，确认两份交付后再运行 synthesis。需要独占同一资源时，给相关任务添加相同的 resource 字段。互斥只在同一份本地任务库中有效。

## 失败后怎么办

以下命令均接在 `python3 relay.py` 后面。

| 情况 | 处理方式 |
|---|---|
| 需要修改 | `reject TASK SHA --note "具体意见"`，下次执行会收到反馈 |
| 超时、退出异常、结果为空或控制程序中断 | 先查原次日志、进程及外部操作结果。未确认前保留占用，不自动重试 |
| 已确认可以重试 | `reconcile TASK RUN retry --note "已核原次"` |
| 资源已释放但任务应暂停 | `reconcile TASK RUN stop --note "原因"` |
| 两次尝试仍未成功 | 暂停该任务。调整方案后使用 `resume TASK RUN --note "新方案"` |

默认单次运行上限 600 秒，可在双横线前加 `--timeout 90`。超时处理针对本地进程组，无法保证远端停止计费。程序不提供沙箱、独立身份认证或跨机器资源锁。只运行可信命令，保管好本地数据，每个项目都应把 `.relay/` 排除在 Git 之外。

## 适用边界

每个目录导入一次计划。已确认的任务在该计划里定版，修改方案可另建目录。当前版本专注于文本交接，代码合并、浏览器控制和外部提交仍由原有工具负责。可运行 `python3 -B -m unittest discover -s tests -v` 验证本地行为。Codex、本地路由的 Claude Code 和 Antigravity CLI 上的 Gemini Neon 已完成真实三方交接。旧 Gemini CLI 仅通过本地模拟服务验证。尚未测得成本节省。
