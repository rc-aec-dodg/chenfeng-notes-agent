# 晨风笔记 · Agent 本机工具与技能

从 Mac 上授权的一篇或一组文稿里查找原句、引用行号，或在写作台确认修改。日常使用晨风笔记无需安装。

[下载完整工具包](https://github.com/rc-aec-dodg/chenfeng-notes-agent/releases/latest) · [Hermes Agent](docs/hermes.md) · [腾讯 WorkBuddy](docs/workbuddy.md) · [工具参数](skills/chenfeng-notes/references/tools.md)

- 首次使用请下载完整工具包，解压到固定的本机目录。它包含命令行工具、MCP 服务和技能。
- 已有工具只想更新技能，可以单独下载 `chenfeng-notes.zip`。技能告诉 Agent 该如何查找和引用，无法单独连接文稿。
- 试用时请只授权一个测试目录，关闭写入和回收站权限。例如在测试文稿中写入「蓝桉检查 7391」，让 Agent 在晨风笔记中找到这句话，返回相对路径、行号和原句。

适用于带「设置 → 本机工具 → 访问范围」的 Mac 版写作台。需要本机 Python 3.9 或更新版本，无须安装其他 Python 包。只在愿意让所选客户端读取的资料范围内使用。第三方客户端可能把读到的内容发送给其模型服务。

## 首次授权

1. 在写作台打开目标知识库，选择「设置 → 本机工具 → 选择连接文件夹」。建议选择空的本机专用文件夹，避开同步盘、知识库和共享目录。
2. 确认库名和目录。初始仅可查看、搜索和定位。写入和移入回收站需要分别打开。点击「确认授权」。
3. 复制设置显示的完整路径，最后一段应为 `.qenari-tools`。本机工具共用这一条活动授权，同一用户下可访问连接目录的程序共享其范围。不同信任级别的客户端请分时连接。不要分享连接文件。
4. 保持写作台打开。从解压后的目录运行以下命令，用授权结果中的库 ID 替换示例。内置库的 ID 是 `app`。连接不能切换知识库。

```sh
export CF_CODE_BRIDGE='/path/to/connection-folder/.qenari-tools'
python3 cfcode.py --read-only libraries
python3 cfcode.py --read-only --library app current
python3 cfcode.py --read-only --library app list
python3 cfcode.py --read-only --library app search '验收' --limit 3
python3 cfcode.py --read-only --library app section '文稿ID' --revision '版本' --start 5 --end 9
```

目录每页最多 200 项，读取行段每页最多 200 行。单篇全文读写上限为 2 MiB。库外临时文件和未保存草稿不可读。切换库、切换账号、退出、重新授权或断开后，原会话失效。重新授权后需要重连客户端。连接文件夹的书签可以保留，访问授权不会随应用重启恢复。

## 选择客户端

| 客户端 | 接入方式 |
| --- | --- |
| Hermes Agent | [使用本地 MCP 和技能](docs/hermes.md)，示例仅启用四项查询 |
| 腾讯 WorkBuddy | [上传技能并选择本机调用方式](docs/workbuddy.md)，本地命令可用性取决于客户端和组织设置 |
| Codex | 将技能目录放入所选配置的 skills 目录，按下例注册本机工具 |
| DeepSeek Harness | 加载技能，用获准的本机命令行，先查授权范围再搜索 |

`--read-only` 只提供列库、当前文稿、目录、搜索、分段和全文读取。该选项约束这个工具进程，无法限制客户端已拥有的其他文件或终端权限。若确实需要定位或修改，再移除该参数并核对应用内授权。

将 `skills/chenfeng-notes` 复制到选定客户端的技能目录，或指定该技能所在路径。技能提供调用规则，实际权限由写作台控制。支持标准输入输出 MCP 的客户端可将命令设为 `python3`，参数依次为脚本绝对路径、`--bridge`、连接目录绝对路径、`--read-only`、`mcp`。示例命令会修改相应客户端配置，仅在决定安装时执行。

```sh
codex mcp add notes -- python3 '/path/to/cfcode.py' --bridge '/path/to/connection-folder/.qenari-tools' --read-only mcp
```

每次新建连接后都要实际调用 `cfcode_libraries` 核对授权。保留既有 `qenari.py` 兼容入口和 `QENARI_BRIDGE` 变量。升级后同样需要本次授权。

## 修改与恢复

先通过 `read` 获取当前版本。使用原 ID 和 revision 提交完整 Markdown。在写作台逐项确认，默认取消。版本变化时重新读取和比较。若发生超时，先核实目标再决定是否重试。

本机工具页列出本次窗口中当前授权最近 20 次修改。上一次覆盖后且版本仍匹配时可撤销。其他历史通过文件历史或回收站查看。应用库中移除分类会将文稿移至上级，文件夹库会将整棵目录移入回收站。关闭权限后请再次确认授权，或直接断开连接。

[工具及参数](skills/chenfeng-notes/references/tools.md) · [文稿格式和修改规则](skills/chenfeng-notes/references/edit.md)
