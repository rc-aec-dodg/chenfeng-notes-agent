"""Synthetic stdio calls. No access to the live application bridge."""
import json, os, re, select, subprocess, sys, tempfile, time, uuid
from contextlib import contextmanager
from pathlib import Path
root=Path(__file__).resolve().parents[1]
version=subprocess.check_output([sys.executable, "-B", root/"cfcode.py", "--version"],text=True).strip()
assert re.fullmatch(r"\d+\.\d+\.\d+",version)


def command(folder, timeout="1"):
    return [sys.executable, "-B", root/"cfcode.py", "--bridge", folder, "--timeout", timeout]


@contextmanager
def session(folder, timeout="3"):
    """Use real stdio, one outstanding request at a time, with a bounded wait."""
    with subprocess.Popen([*command(folder, timeout), "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as client:
        seq = 0

        def call(tool, args, *, on_request=None, error=None):
            nonlocal seq
            seq += 1
            payload = {"jsonrpc": "2.0", "id": seq, "method": "tools/call",
                       "params": {"name": "cfcode_" + tool, "arguments": args}}
            client.stdin.write(json.dumps(payload) + "\n")
            client.stdin.flush()
            if on_request:
                deadline = time.monotonic() + 3
                while not (files := list(folder.glob("*.request.json"))):
                    assert client.poll() is None and time.monotonic() < deadline, tool
                    time.sleep(.01)
                assert len(files) == 1
                request = files[0]
                assert request.stat().st_mode & 0o077 == 0
                claim = request.with_name(request.name.replace(".request.", ".running."))
                request.rename(claim)
                try:
                    body = json.loads(claim.read_text())
                    assert body["action"] == tool.replace("_", "-") and body["args"] == args
                    assert time.time() < body["expires"] <= time.time() + float(timeout)
                    assert body["session"] == json.loads((folder/"connection.json").read_text())["session"]
                    on_request(request.with_name(request.name.replace(".request.", ".response.")))
                finally:
                    claim.unlink()
            assert select.select([client.stdout], [], [], float(timeout) + 2)[0], tool
            row = client.stdout.readline()
            assert row, "MCP process closed before responding"
            assert str(folder) not in row, "MCP response exposed the local connection path"
            message = json.loads(row)
            assert message["id"] == seq
            result = message["result"]
            body = json.loads(result["content"][0]["text"])
            if error:
                codes = {error} if isinstance(error, str) else error
                assert result["isError"] and body["code"] in codes, body
            else:
                assert not result.get("isError"), body
                return body

        try:
            yield call
            client.stdin.close()
            assert client.wait(timeout=3) == 0, client.stderr.read()
        finally:
            if client.poll() is None:
                client.kill()


def grant(folder, **changes):
    fields = {"session": str(uuid.uuid4()), "library": "app", "directory": "项目/甲",
              "write": False, "trash": False, **changes}
    atomic_json(folder/"connection.json", fields)


def atomic_json(path, fields):
    stage = path.parent/".stub"
    with stage.open("x") as out:
        os.fchmod(out.fileno(), 0o600)
        json.dump(fields, out)
    stage.replace(path)


def scope_cases(folder):
    app = {"library": "app"}
    note = {**app, "path": "项目/甲/记录.md"}
    read = {"markdown": "\ufeff# 记录\r\n蓝桉", "revision": "v1"}

    def reply(path):
        atomic_json(path, {"ok": True, "result": read})

    def reauthorize(path):
        grant(folder, write=True)
        reply(path)

    # A running server must never acquire a new grant implicitly.
    with session(folder) as call:
        call("libraries", {}, error="disconnected")
        grant(folder)
        call("libraries", {}, error="disconnected")
    with session(folder) as call:
        call("current", {"library": "other"}, error="library_denied")
        call("write", {**note, "markdown": "new", "revision": "v1"}, error="read_only")
        call("mkdir", {**app, "path": "项目/甲/新目录"}, error="read_only")
        call("trash_note", {**note, "revision": "v1"}, error="trash_denied")
        for value in ("项目", "项目/甲方", "项目/乙/记录.md"):
            call("list", {**app, "directory": value}, error="outside_scope")
        for value in ("项目/甲/../乙", "/项目/甲", "项目/甲//文件", "项目/甲/.隐藏", "项目/甲/子\\文件"):
            call("read", {**app, "path": value}, error="invalid_path")
        assert call("read", note, on_request=reply) == read
        call("read", note, on_request=reauthorize, error="connection_changed")
        call("current", app, error="disconnected")
    with session(folder) as call:
        call("trash_directory", {**app, "directory": "项目/甲/子"}, error="trash_denied")
        call("write", {**app, "directory": "项目/乙", "markdown": "new"}, error="outside_scope")
        call("write", {**app, "filename": "../逃逸.md", "markdown": "new"}, error="invalid_path")
        call("write", {**note, "markdown": "new", "revision": "v1"}, error="revision_changed",
             on_request=lambda path: atomic_json(path, {"ok": False, "error": {"code": "revision_changed"}}))
        (folder/"connection.json").unlink()
        call("current", app, error="disconnected")
    grant(folder, trash=True)
    with session(folder, "1") as call:
        call("write", {**app, "markdown": "new"}, error="read_only")
        call("libraries", {}, error="workspace_unavailable")
        call("trash_note", {**note, "revision": "v1"}, on_request=lambda _: None, error="outcome_unknown")
    assert not list(folder.glob("*.request.json")) and not list(folder.glob(".staged-*"))


def invalid_responses(folder):
    # A nonregular reply must neither disclose data nor stall the stdio loop.
    target = folder.parent/"unauthorized.json"
    atomic_json(target, {"ok": True, "result": {"markdown": "outside"}})
    with session(folder, "1") as call:
        for insert in (lambda p: p.symlink_to(target), lambda p: os.link(target, p), os.mkfifo):
            call("libraries", {}, on_request=insert, error={"connection_changed", "local_error", "invalid_response"})
        for malformed in ([], {"ok": True}, {"ok": False, "error": None}):
            call("libraries", {}, on_request=lambda p: atomic_json(p, malformed), error="invalid_response")
        call("libraries", {}, on_request=lambda p: atomic_json(p, {"ok": False, "error": {"code": "expired"}}),
             error="expired")
    assert target.exists()


def invalid_connections(folder):
    def disconnected():
        output = subprocess.run([*command(folder), "list", "项目/甲"], capture_output=True, text=True, timeout=5)
        assert output.returncode == 1 and not output.stdout
        assert str(folder) not in output.stderr
        assert output.stderr.startswith("{") and json.loads(output.stderr)["code"] == "disconnected", output.stderr

    auth = folder/"connection.json"
    grant(folder)
    other = folder.parent/"other.json"
    auth.rename(other)
    auth.symlink_to(other)
    disconnected()
    auth.unlink()
    os.link(other, auth)
    disconnected()
    auth.unlink()
    os.mkfifo(auth)
    disconnected()
    auth.unlink()
    for invalid in ({"directory": True}, {"directory": "项目/../乙"}, {"library": None},
                    {"write": 1}, {"trash": "false"}, {"session": ""}):
        grant(folder, **invalid)
        disconnected()
    parent_alias = folder.parent/"alias-parent"
    parent_alias.symlink_to(folder.parent, target_is_directory=True)
    output = subprocess.run([*command(parent_alias/folder.name), "mcp"], input="", capture_output=True, text=True, timeout=5)
    assert output.returncode == 1 and json.loads(output.stderr)["code"] == "bridge_unavailable"


def query_only(folder):
    grant(folder, write=True, trash=True)
    cli = [*command(folder), "--read-only"]
    # An assistant must not be able to invoke a hidden action by guessing its name.
    calls = [
        ("write", {"library": "app", "markdown": "test"}),
        ("locate", {"library": "app", "line": 1, "revision": "v1", "id": "a"}),
        ("mkdir", {"library": "app", "path": "项目/甲/新"}),
        ("trash_note", {"library": "app", "revision": "v1", "id": "a"}),
        ("trash_directory", {"library": "app", "directory": "项目/甲/新"}),
        ("search", {"library": "app", "query": "q", "limit": True}),
        ("search", {"library": "app", "query": "q", "limit": 31}),
        ("read", {"library": "app", "id": []}),
    ]
    messages = [{"jsonrpc": "2.0", "id": 0, "method": "tools/list"}]
    for i, (tool, args) in enumerate(calls, 1):
        messages.append({"jsonrpc": "2.0", "id": i, "method": "tools/call",
                         "params": {"name": "cfcode_"+tool, "arguments": args}})
    run = subprocess.run([*cli, "mcp"], input="".join(json.dumps(m)+"\n" for m in messages),
                         text=True, capture_output=True, timeout=6, check=True)
    listed, *rejected = map(json.loads, run.stdout.splitlines())
    assert {t["name"] for t in listed["result"]["tools"]} == {
        "cfcode_"+t for t in ("libraries","list","search","current","section","read")}
    assert len(rejected) == len(calls) and all(e["error"]["code"] == -32602 for e in rejected)
    result = subprocess.run([*cli, "write", "--file", "/unavailable/fixture.md"], capture_output=True, timeout=4)
    assert result.returncode == 1 and json.loads(result.stderr)["code"] == "read_only"
    assert not list(folder.glob("*.request.json"))


with tempfile.TemporaryDirectory() as scratch:
    bridge=Path(scratch).resolve()/".qenari-tools"
    bridge.mkdir(mode=0o700)
    for prefix in ("cfcode","qenari"):
        def invoke(path):
            requests=[{"method":"initialize","id":1},{"method":"notifications/initialized"},
                      {"method":"tools/list","id":2},{"method":"tools/call","id":3,"params":{"name":prefix+"_trash_note","arguments":{"library":"app"}}},
                      {"method":"tools/call","id":4,"params":{"name":prefix+"_libraries","arguments":{}}}]
            return subprocess.run([sys.executable,"-B",root/(prefix+".py"),"--bridge",path,"--timeout","1","mcp"],
                input="".join(json.dumps(dict(row,jsonrpc="2.0"))+"\n"for row in requests),capture_output=True,text=True,timeout=8)
        output=invoke(bridge)
        assert output.returncode==0,output.stderr
        hello,listed,bad,timeout=map(json.loads,output.stdout.splitlines())
        assert hello["result"]["serverInfo"]["version"]==version
        names = {"libraries", "list", "current", "read", "search", "section", "locate",
                 "write", "mkdir", "trash_note", "trash_directory"}
        assert {prefix+"_"+name for name in names} == {t["name"] for t in listed["result"]["tools"]}
        readonly = {"libraries", "list", "current", "read", "search", "section"}
        assert {prefix+"_"+name for name in readonly} == {
            t["name"] for t in listed["result"]["tools"] if t["annotations"]["readOnlyHint"]}
        assert bad["error"]["code"]==-32602 and timeout["result"]["isError"]
        assert not list(bridge.iterdir())
        alias=bridge.parent/prefix/".qenari-tools"
        alias.parent.mkdir()
        alias.symlink_to(bridge,target_is_directory=True)
        assert invoke(alias).returncode!=0
    scope_cases(bridge)
    invalid_responses(bridge)
    invalid_connections(bridge)
    query_only(bridge)
print("PASS",version,"both namespaces, 11 tools, 6 query-only tools, argument validation, session pinning, scope, timeouts and file validation")
