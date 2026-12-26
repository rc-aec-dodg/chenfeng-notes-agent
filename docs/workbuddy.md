# 在 Mac 上用腾讯 WorkBuddy 查晨风笔记

适用于腾讯 WorkBuddy 桌面端的本地任务。先给晨风笔记一个只含测试文稿的授权范围，再配置连接。技能只提供操作指引，安装技能不会自动授权笔记库。

## 准备

1. 将完整工具包解压至本机独立文件夹。保留 `cfcode.py`，用终端的 `command -v python3` 和 `python3 --version` 核对 Python 路径和版本（3.9 或更新）。
2. 在晨风笔记的测试目录保存一篇含「蓝桉检查 7391」的文稿。按[首次授权](../README.md)仅授权该目录，关闭写入和回收站权限。保持写作台打开。
3. 在 WorkBuddy 新建一个使用单独空文件夹的本地任务。保留默认的权限询问。不要将笔记库、系统用户目录或连接文件夹设为任务工作区。工具返回的内容可能会交给所选的模型处理。[WorkBuddy 本地任务和权限](https://www.workbuddy.ai/docs/zh/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Task-Bar)

## 导入技能（可选）

打开「技能 → 添加技能 → 上传技能」，选择只包含 `SKILL.md` 和 `references/` 的本地技能包。也可以从完整工具包中的 [skills/chenfeng-notes](../skills/chenfeng-notes/) 目录单独打包，按客户端要求选择格式。不要上传整个工具仓库、连接文件或文稿。完成安全检查后，核对本地技能列表中的 `chenfeng-notes`。通过上传安装的技能默认可供其他项目调用。[WorkBuddy 技能文档](https://www.workbuddy.ai/docs/zh/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills)

## 选择一种本地调用方式

### 客户端提供本地命令型 MCP 时

在左侧「连接器」中选择「自定义连接器」。腾讯桌面端文档确认支持自定义 MCP，但未列出所有版本支持的传输方式。仅在页面明确提供本地命令或 stdio 时使用下表。若只接受远程网址，请改用后面的本机命令行方式。[WorkBuddy 连接器文档](https://www.workbuddy.ai/docs/zh/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Connector)

| 字段 | 内容 |
| --- | --- |
| 名称 | `chenfeng_notes` |
| 命令 | Python 3 的绝对路径 |
| 参数 1 | 解压后的 `cfcode.py` 绝对路径 |
| 参数 2 | `--bridge` |
| 参数 3 | 晨风笔记显示的完整路径，以 `.qenari-tools` 结尾 |
| 参数 4 | `--read-only` |
| 参数 5 | `mcp` |

路径含空格时仍作为一个参数传入。无需指定模型密钥。请保留其他连接器，勿将此本机程序公开成网络服务。启用后，在本地任务中发送以下请求。

> 只使用晨风笔记连接器，通过 cfcode_libraries 确认授权目录，用 cfcode_search 搜索“蓝桉检查 7391”，再用 cfcode_section 带原 revision 读取命中行。返回相对路径、行号和原句。无权访问时停止。

### 允许本机命令行的任务

将示例中的占位路径替换为实际路径。先自行在本机终端验证第一条，核对授权范围。第二条中的 `LIBRARY_ID` 要替换成第一条返回的库 ID。

```sh
'/path/to/python3' '/path/to/cfcode.py' --read-only --bridge '/path/to/connection-folder/.qenari-tools' libraries
'/path/to/python3' '/path/to/cfcode.py' --read-only --bridge '/path/to/connection-folder/.qenari-tools' --library 'LIBRARY_ID' search '蓝桉检查 7391' --limit 1
```

如愿意让 WorkBuddy 看到这些路径，可在支持本机命令的任务里指定同样的脚本和授权路径，让它仅运行上述两条命令，逐次检查命令后再允许。若组织策略或沙箱禁止执行，请保留限制，只在终端自行检查。不要在对话中粘贴连接文件、密钥或真实笔记。

## 撤销与排查

正常情况下，结果只会指向已授权的测试文稿。若只能列出工具、无法读取，请核对是否保持写作台打开、当前库是否正确、文稿是否保存。重新授权后，关掉并重启本次连接器以获取新会话。

在晨风笔记「本机工具」里断开可立即撤销同一连接的授权。在 WorkBuddy 中关闭此次连接器的开关，按需停用或卸载技能。单独关闭技能不会撤销命令行权限。

以上按 WorkBuddy 桌面端官方文档和本项目工具接口编写，未在真实 WorkBuddy 账号中联调。
