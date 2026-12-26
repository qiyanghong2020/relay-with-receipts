# v0.2 · CLI workers

[中文](#中文操作) · [Validation log](validation.md)

Use one adapter with three local clients. Install and authenticate the client you intend to run first. Relay uses its existing configuration, including any provider routing. Credentials belong in the client's own login flow. Never put secrets in the task plan, worker name or review notes.

| Selector | Invocation | Source of the deliverable |
|---|---|---|
| [codex](https://developers.openai.com/codex/noninteractive/) | Ephemeral read-only exec, prompt on stdin | Last-message file. Console chatter is discarded. |
| [claude](https://code.claude.com/docs/en/cli-reference) | Print mode, built-in tools disabled, no session persistence | Successful JSON result only |
| [gemini](https://geminicli.com/docs/cli/headless/) | Noninteractive plan mode with JSON output | Nonempty response field, errors rejected |

Each client runs in a new empty temporary directory. Gemini skips the directory trust prompt only there. Use trusted clients and configurations. Read-only modes and text instructions do not prevent every tool call or outbound request. Credentials, environment variables, client hooks and user settings may be inherited. Only use inputs you may send to the selected provider. Keep .relay private. Logs may contain prompts, paths and model responses.

## Three-stage exercise

Run this shell recipe from the cloned repository. Keep the same terminal for all steps. The example deliberately includes an incorrect claim. Choose the workers you have access to. A label records your choice, not a verified model identity.

```sh
R="$PWD"
work=$(mktemp -d)
echo "$work"
cd "$work"
relay() { python3 "$R/relay.py" "$@"; }
worker() {
    task=$1
    client=$2
    shift 2
    relay run "$task" --worker "$client" --timeout 240 -- python3 "$R/adapters/cli.py" "$client" "$@"
}
relay init "$R/examples/verification.json"
worker draft codex
relay status --board
```

Review the actual text before each approval. Replace RUN_ID and SHA256 with columns 6 and 7 from the current task row. Use the entire digest.

```sh
cat .relay/RUN_ID/output.txt
relay accept draft SHA256 --note "Verified both denominators"
worker audit claude
relay status
```

Inspect the audit. If the reviewer correctly resolves the false claim, accept that version.

```sh
cat .relay/RUN_ID/output.txt
relay accept audit SHA256 --note "Verified the correction"
worker final gemini
relay status
```

Read the final deliverable and verify the limitation before accepting it. Then check all three dependency edges.

```sh
cat .relay/RUN_ID/output.txt
relay accept final SHA256 --note "Checked the figures and limitations"
python3 "$R/examples/check_handoff.py"
relay status --board
```

To select a specific model, append `--model MODEL_ID` to a worker invocation. For a two-client exercise, choose a second Codex model for the final step instead of Gemini **before** dispatching it. A CLI name alone does not establish which model ran.

If a client fails, inspect `.relay/RUN_ID/stderr.log` privately and check the original request. After confirming there is no outstanding work or external effect, use `relay reconcile TASK RUN_ID retry --note "reason"`. Two unsuccessful attempts put the task on hold. A timeout does not establish whether a provider charged for the call. Relay never automatically resends it.

## 中文操作

先在本机安装并登录所需客户端。以上命令在同一个终端分段执行。示例用虚构数据模拟分析、复核和汇总。每个阶段用 `relay status` 查看第六列运行编号和第七列完整指纹，阅读实际输出后再确认。只有确认过的上游文本才会进入下一步。

- 默认继承各 CLI 的模型和路由，也可以在 worker 命令末尾加 `--model 模型标识`。客户端名称不保证实际后端身份。
- Gemini 在新建的空临时目录运行，使用计划模式并跳过该临时目录的信任提示。三个客户端都可能继承全局设置。不要把敏感资料发给未经批准的服务。
- 只有两个可用客户端时，可以在派发最后一步之前，选择另一模型完成汇总。遇到超时或登录失败，先核原次再决定是否重试。
- 最后的校验程序会逐项检查交付物、验收记录和下游收到的原文。语义准确性仍由审阅者确认。完整测试范围见[验证记录](validation.md)。
