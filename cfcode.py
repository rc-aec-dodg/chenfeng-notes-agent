#!/usr/bin/env python3
"""晨风笔记 command line and local stdio MCP server."""

import argparse
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time
import uuid


# This is the connector's release, independent of the installed app.
VERSION = "0.2.50"


MAX_WIRE = 14 * 1024 * 1024
MAX_MARKDOWN = 2 * 1024 * 1024
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


class LocalToolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

    def payload(self):
        return {"code": self.code, "message": str(self)}


def bridge_directory(value):
    if not value:
        raise LocalToolError("bridge_required", "Use --bridge with the path shown in 晨风笔记 → Settings → Local tools.")
    try:
        directory = Path(value).expanduser().absolute()
        if directory.resolve(strict=True) != directory:
            raise LocalToolError("bridge_unavailable", "Use the original connection folder without aliases.")
        info = directory.lstat()
    except (RuntimeError, OSError) as exc:
        raise LocalToolError("bridge_unavailable", "The 晨风笔记 connection folder is unavailable.") from exc
    if (directory.name != ".qenari-tools" or not stat.S_ISDIR(info.st_mode)
            or info.st_mode & 0o077 or info.st_uid != os.getuid()):
        raise LocalToolError("bridge_unavailable", "Select the private connection folder shown by 晨风笔记.")
    return directory


def connection(directory):
    """The transport is local. Only the running app may grant access."""
    try:
        fd = os.open(directory / "connection.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_nlink != 1 or info.st_size > 32768):
                return {}
            value = json.loads(file.read(32769))
            if not isinstance(value, dict):
                return {}
            root = value.get("directory")
            if (isinstance(value.get("session"), str) and value["session"]
                    and isinstance(value.get("library"), str) and value["library"]
                    and isinstance(value.get("write"), bool) and isinstance(value.get("trash"), bool)
                    and isinstance(root, str) and len(root) <= 4096
                    and (not root or all(part and not part.startswith(".") and "\\" not in part for part in root.split("/")))):
                return value
    except (OSError, ValueError):
        pass
    return {}


def send(directory, action, args, timeout, pinned=None):
    directory = bridge_directory(directory)
    grant = connection(directory)
    if not grant or (pinned is not None and pinned != grant.get("session")):
        raise LocalToolError("disconnected", "Authorize a workspace and reconnect the client.")
    if action != "libraries" and grant.get("library") != args.get("library"):
        raise LocalToolError("library_denied", "Choose the granted library.")
    if action in ("write", "mkdir") and grant.get("write") is not True:
        raise LocalToolError("read_only", "Writing is disabled.")
    if action.startswith("trash-") and grant.get("trash") is not True:
        raise LocalToolError("trash_denied", "Moving to the recycle bin is disabled.")
    for key in ("path", "directory", "filename"):
        path = args.get(key)
        if not path:
            continue
        if (not isinstance(path, str) or "\\" in path or
                any(not s or s.startswith(".") for s in path.split("/")) or (key == "filename" and "/" in path)):
            raise LocalToolError("invalid_path", "Use a visible relative path.")
        root = grant.get("directory", "")
        if key != "filename" and root and path != root and not path.startswith(root + "/"):
            raise LocalToolError("outside_scope", "Outside the granted directory.")
    identifier = str(uuid.uuid4())
    request = directory / (identifier + ".request.json")
    response = directory / (identifier + ".response.json")
    payload = json.dumps({"expires": time.time() + timeout, "action": action, "args": args,
                          "session": grant["session"]}, ensure_ascii=False).encode()
    if len(payload) > MAX_WIRE:
        raise LocalToolError("too_large", "The request exceeds the local bridge limit.")
    with tempfile.NamedTemporaryFile(prefix=".staged-", dir=directory, delete=False) as handle:
        staged = Path(handle.name)
        try:
            handle.write(payload)
            handle.flush()
            handle.close()
            os.replace(staged, request)
        finally:
            staged.unlink(missing_ok=True)

    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            try:
                fd = os.open(response, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except FileNotFoundError:
                time.sleep(0.15)
                continue
            with os.fdopen(fd, "rb") as handle:
                stat_result = os.fstat(handle.fileno())
                if (not stat.S_ISREG(stat_result.st_mode) or stat_result.st_uid != os.getuid()
                        or stat_result.st_nlink != 1 or connection(directory) != grant):
                    raise LocalToolError("connection_changed", "Request outcome unknown. Check the document before retrying.")
                contents = handle.read(MAX_WIRE + 1)
            response.unlink()
            if len(contents) > MAX_WIRE:
                raise LocalToolError("too_large", "The result exceeds the local bridge limit.")
            reply = json.loads(contents)
            if not isinstance(reply, dict) or (reply.get("ok") is True and "result" not in reply):
                raise LocalToolError("invalid_response", "Check the document before retrying.")
            if reply.get("ok") is True:
                return reply["result"]
            issue = reply.get("error", {})
            if not isinstance(issue, dict):
                raise LocalToolError("invalid_response", "Check the document before retrying.")
            raise LocalToolError(issue.get("code", "workspace_error"), issue.get("message", "晨风笔记 could not complete the request."))
        try:
            request.unlink()
        except FileNotFoundError as exc:
            raise LocalToolError("outcome_unknown", "晨风笔记 took the request but did not return in time. Check the destination before retrying.") from exc
        raise LocalToolError("workspace_unavailable", "Keep the 晨风笔记 writing workspace open with the local connection enabled.")
    finally:
        request.unlink(missing_ok=True)


def markdown_from_file(filename):
    if filename == "-":
        data = sys.stdin.buffer.read(MAX_MARKDOWN + 1)
    else:
        with Path(filename).expanduser().open("rb") as handle:
            data = handle.read(MAX_MARKDOWN + 1)
    if len(data) > MAX_MARKDOWN:
        raise LocalToolError("too_large", "Markdown must be at most 2 MiB.")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LocalToolError("invalid_markdown", "Read or write a UTF-8 Markdown file.") from exc


TEXT = {"type": "string"}
LIBRARY = {"type": "string", "description": "Use the granted ID returned by the libraries tool."}
DIRECTORY = {"type": "string", "description": "Slash-separated directory path inside the selected library."}
NOTE = {"id": TEXT, "path": TEXT}
REVISION = {"type": "string", "description": "The revision returned by the latest read."}
TOOL_DEFINITIONS = [
    ("libraries", "Return only the granted workspace and its scope.", {}, [], True),
    ("current", "Get the saved, authorized active note and revision, without its body.", {}, ["library"], True),
    ("search", "Literal search in authorized Markdown. Returns short citations with one-based line numbers.",
     {"query": TEXT, "limit": {"type": "integer", "minimum": 1, "maximum": 30}}, ["library", "query"], True),
    ("section", "Read a heading or one-based line range. Check the revision before citing.",
     {**NOTE, "heading": TEXT, "start": {"type":"integer"}, "end":{"type":"integer"}, "revision":REVISION},
     ["library"], True),
    ("locate", "Reveal a citation in the app if the revision still matches.",
     {**NOTE, "line":{"type":"integer"}, "revision":REVISION}, ["library","line","revision"], False),
    ("list", "List notes and directories with paths and IDs. An empty directory lists the library.",
     {"directory": DIRECTORY, "offset": {"type": "integer", "minimum": 0}}, ["library"], True),
    ("read", "Read a Markdown note by ID or exact relative path. Returns the Markdown and its revision.",
     NOTE, ["library"], True),
    ("mkdir", "Create a directory under an existing parent. Set project for a root level project.",
     {"path": DIRECTORY, "project": {"type": "boolean"}}, ["library", "path"], False),
    ("write", "Create a Markdown note in the selected directory or default Notes folder. Folder libraries require filename. To replace a note, pass its ID or path and the revision from read.",
     {**NOTE, "directory": DIRECTORY, "filename": TEXT, "markdown": TEXT, "revision": REVISION}, ["library", "markdown"], False),
    ("trash-note", "Move a note into 晨风笔记's Recycle Bin after matching the revision from read.",
     {**NOTE, "revision": REVISION}, ["library", "revision"], False),
    ("trash-directory", "Move a directory into 晨风笔记's Recycle Bin. In the built-in library its documents move to the parent. In a folder library the directory and its contents move together.",
     {"directory": DIRECTORY}, ["library", "directory"], False),
]


def tools(namespace):
    for action, description, properties, required, read_only in TOOL_DEFINITIONS:
        if "library" in required:
            properties = {"library": LIBRARY, **properties}
        yield {"name": namespace + "_" + action.replace("-", "_"), "description": description,
               "inputSchema": {"type": "object", "properties": properties, "required": required,
                               "additionalProperties": False},
               "annotations": {"readOnlyHint": read_only, "destructiveHint": action == "write" or action.startswith("trash"),
                               "openWorldHint": False}}


def serve(directory, timeout, namespace, read_only=False):
    pinned = connection(directory).get("session", "")
    supported_tools = {item["name"]: item for item in tools(namespace)
                       if not read_only or item["annotations"]["readOnlyHint"]}

    def handle(method, params):
        if method == "initialize":
            version = params.get("protocolVersion")
            return {"protocolVersion": version if version in VERSIONS else VERSIONS[0],
                    "capabilities": {"tools": {}}, "serverInfo": {"name": namespace, "title": "晨风笔记", "version": VERSION}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": list(supported_tools.values())}
        if method == "tools/call":
            name, arguments = params.get("name"), params.get("arguments", {})
            tool = supported_tools.get(name) if isinstance(name, str) else None
            if not tool or not isinstance(arguments, dict):
                raise LocalToolError("invalid_params", "Choose a 晨风笔记 tool and supply object arguments.")
            schema = tool["inputSchema"]
            if set(schema["required"]) - arguments.keys() or arguments.keys() - schema["properties"].keys():
                raise LocalToolError("invalid_params", "Check the required and supported tool arguments.")
            for key, value in arguments.items():
                rule = schema["properties"][key]
                if type(value) is not {"string": str, "integer": int, "boolean": bool}[rule["type"]]:
                    raise LocalToolError("invalid_params", "Check the argument types.")
                if type(value) is int and not rule.get("minimum", value) <= value <= rule.get("maximum", value):
                    raise LocalToolError("invalid_params", "Check the argument range.")
            try:
                result = send(directory, name.removeprefix(namespace + "_").replace("_", "-"), arguments, timeout, pinned)
                return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}
            except (LocalToolError, OSError, ValueError) as exc:
                issue = exc.payload() if isinstance(exc, LocalToolError) else {"code": "local_error", "message": "Check the local connection and document."}
                return {"isError": True, "content": [{"type": "text", "text": json.dumps(issue, ensure_ascii=False)}]}
        raise LocalToolError("method_not_found", "Unknown MCP method.")

    def reply(message):
        print(json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False), flush=True)

    for line in sys.stdin.buffer:
        try:
            if len(line) > MAX_WIRE:
                raise ValueError("MCP message too large")
            message = json.loads(line)
        except ValueError:
            reply({"id": None, "error": {"code": -32700, "message": "Invalid JSON message."}})
            continue
        if not isinstance(message, dict) or "method" not in message:
            reply({"id": None, "error": {"code": -32600, "message": "Invalid MCP request."}})
            continue
        if "id" not in message:
            continue
        response = {"id": message["id"]}
        try:
            params = message.get("params", {})
            if not isinstance(params, dict):
                raise LocalToolError("invalid_params", "MCP params must be an object.")
            response["result"] = handle(message["method"], params)
        except LocalToolError as exc:
            code = -32601 if exc.code == "method_not_found" else -32602
            response["error"] = {"code": code, "message": str(exc)}
        reply(response)


def parse():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--read-only", action="store_true", help="Allow queries only, without navigation, writes or trash")
    parser.add_argument("--bridge", default=os.environ.get("CF_CODE_BRIDGE") or os.environ.get("QENARI_BRIDGE"), help="Private connection folder created by 晨风笔记")
    parser.add_argument("--timeout", type=float, default=30, help="Maximum time waiting for 晨风笔记")
    parser.add_argument("--library", default="app", help="Library ID. Defaults to the built-in app library")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("libraries", help="List available knowledge bases")
    commands.add_parser("mcp", help="Serve 晨风笔记 tools over stdin and stdout")
    commands.add_parser("current")
    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=8)
    for kind in ("section", "locate"):
        part = commands.add_parser(kind)
        part.add_argument("note")
        part.add_argument("--path", action="store_true")
        part.add_argument("--revision", required=kind == "locate")
        if kind == "section":
            part.add_argument("--heading")
            part.add_argument("--start", type=int)
            part.add_argument("--end", type=int)
        else:
            part.add_argument("--line", type=int, required=True)
    listing = commands.add_parser("list", help="List folders and documents")
    listing.add_argument("directory", nargs="?", default="")
    listing.add_argument("--offset", type=int, default=0)
    read = commands.add_parser("read", help="Read Markdown and its current revision")
    read.add_argument("note")
    read.add_argument("--path", action="store_true", help="Treat note as a library-relative path")
    mkdir = commands.add_parser("mkdir", help="Create a category or a root project")
    mkdir.add_argument("path")
    mkdir.add_argument("--project", action="store_true")
    write = commands.add_parser("write", help="Create or replace a Markdown note")
    write.add_argument("--file", default="-", help="Read a UTF-8 file. Use - for stdin")
    write.add_argument("--directory")
    write.add_argument("--filename")
    target = write.add_mutually_exclusive_group()
    target.add_argument("--id")
    target.add_argument("--path", help="Exact library-relative path to replace, with --revision")
    write.add_argument("--revision")
    trash = commands.add_parser("trash-note", help="Move a document into the Recycle Bin")
    trash.add_argument("id")
    trash.add_argument("--revision", required=True)
    directory = commands.add_parser("trash-directory", help="Move a directory into the Recycle Bin")
    directory.add_argument("directory")
    return parser.parse_args()


def main(namespace="cfcode"):
    options = vars(parse())
    try:
        directory = bridge_directory(options.pop("bridge"))
        action, timeout = options.pop("action"), options.pop("timeout")
        if not 1 <= timeout <= 110:
            raise LocalToolError("invalid_timeout", "--timeout must be between 1 and 110 seconds.")
        read_only = options.pop("read_only")
        if action == "mcp":
            serve(directory, timeout, namespace, read_only)
            return 0
        if read_only and action not in {name for name, *_, allowed in TOOL_DEFINITIONS if allowed}:
            raise LocalToolError("read_only", "Only queries are available in read-only mode.")
        if action == "libraries":
            options.pop("library", None)
        if action == "write":
            options["markdown"] = markdown_from_file(options.pop("file"))
        if action in ("read", "section", "locate"):
            options["path" if options.pop("path") else "id"] = options.pop("note")
        result = send(directory, action, {key: value for key, value in options.items() if value is not None}, timeout)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (LocalToolError, OSError, ValueError) as exc:
        issue = exc.payload() if isinstance(exc, LocalToolError) else {"code": "local_error", "message": "Check the local connection and document."}
        print(json.dumps(issue, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
