# 在 Mac 上用 Hermes Agent 查晨风笔记

适用于运行在同一台 Mac 上的 Hermes Agent 和晨风笔记。若 Hermes 桌面端连接的是远程后端，以下本地路径对远程后端无效。不要把连接目录复制到远端。

## 准备一个只读测试目录

1. 下载并解压完整工具包，保留 `cfcode.py`。在终端用 `command -v python3` 找到 Python 的绝对路径，用 `python3 --version` 确认版本至少为 3.9。
2. 在晨风笔记中只选测试目录，保存一篇含「蓝桉检查 7391」的测试文稿。按[首次授权](../README.md)选择单独的连接文件夹，关闭写入和回收站权限，确认授权，保持写作台打开。
3. 记下应用显示的完整连接路径。最后一段是 `.qenari-tools`。这是本机路径，不能公开连接文件。模型有可能收到工具返回的内容，请先核对所选模型和授权范围。

## 注册本地 MCP 工具

Hermes 支持用标准输入输出启动本地工具，可以按服务筛选允许使用的工具。以下为默认配置的写法，使用其他配置档时请先确认当前档案。[Hermes MCP 文档](https://hermesagent.com/docs/user-guide/features/mcp)

将下方三个路径替换成自己的绝对路径，再合并到当前配置档的 `config.yaml`（默认 `~/.hermes/config.yaml`）。已有 `mcp_servers` 时只添加其下的 `chenfeng_notes` 一项。如有同名服务，先停下检查用途，避免覆盖。无需更改提供商、模型或密钥。

```yaml
mcp_servers:
  chenfeng_notes:
    command: "/path/to/python3"
    args:
      - "/path/to/cfcode.py"
      - "--bridge"
      - "/path/to/connection-folder/.qenari-tools"
      - "--read-only"
      - "mcp"
    tools:
      include:
        - cfcode_libraries
        - cfcode_current
        - cfcode_search
        - cfcode_section
```

此示例只给 Hermes 四个查询工具。若用户明确需要定位，可移除该服务参数中的 `--read-only` 并在允许列表中另加 `cfcode_locate`。若已安装 Hermes 命令行，可运行 `hermes mcp test chenfeng_notes` 检查发现工具的情况。新开会话，或在支持的会话中执行 `/reload mcp`。能列出工具后还需检查实际授权。

## 可选的查询技能

先检查[技能内容](../skills/chenfeng-notes/SKILL.md)。将整个 `skills/chenfeng-notes` 文件夹复制到当前配置档的技能目录，保留 `references` 子目录。默认位置是 `~/.hermes/skills/chenfeng-notes/SKILL.md`。若已有同名技能，请先核对。新开会话即可测试，技能本身不授予文稿权限。[Hermes 技能文档](https://hermesagent.com/docs/user-guide/features/skills)

## 验证与断开

在新会话中发送以下请求。

> 仅通过晨风笔记的本机工具核对授权范围，搜索“蓝桉检查 7391”，用搜索返回的文稿 ID 和 revision 读取命中行。只回答相对路径、行号和这一句。无法连接时停止，不扫描电脑或修改笔记。

核对库、目录和引文。Hermes 可能在工具名称前加上服务前缀。若连接失效，请在晨风笔记中重新授权后重载 MCP，旧进程无法沿用新授权。

要立即撤销，先在晨风笔记的「本机工具」中断开连接。使用同一授权的其他客户端也会断开。如需移除集成，仅移除刚才添加的 `chenfeng_notes` 配置，重载 MCP，并按需移走本次复制的技能目录。无需改动其他配置。

已在临时配置中验证 Hermes 命令行能识别技能并发现 6 个只读工具。`mcp test` 显示服务公开的工具，实际会话中还需核对上述 4 项允许列表。客户端工具过滤无法限制其可能拥有的其他文件或终端权限，请独立管理这些权限。
