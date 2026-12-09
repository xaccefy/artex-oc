#!/usr/bin/env python3
"""Local Ghidra MCP server for OpenCode: wraps /opt/ghidra headless analyzer.

Tools mirror the upstream ARTEX ghidra skill contract:
  ghidra_status, ghidra_analyze, ghidra_job, ghidra_functions,
  ghidra_decompile, ghidra_strings, ghidra_attack_surface
Analysis runs analyzeHeadless with DecompileExport.java; jobs are
synchronous-on-disk state (poll ghidra_job until done).
"""

import json, os, re, subprocess, sys, threading, uuid
from pathlib import Path

HOME = Path.home()
HEADLESS = Path("/opt/ghidra/support/analyzeHeadless")
SCRIPT_DIR = HOME / ".local/share/ghidra-mcp/ghidra-scripts"
# NOTE: no dot-leading path elements (e.g. .local) — Ghidra rejects project paths containing them.
JOBS = HOME / "tools/ghidra-mcp-jobs"
JOBS.mkdir(parents=True, exist_ok=True)
JAVA_HOME = os.environ.get("JAVA_HOME", "/usr/lib/jvm/default")
CLIP = 48000


def job_dir(jid):
    return JOBS / jid


def load_state(jid):
    f = job_dir(jid) / "state.json"
    return json.loads(f.read_text()) if f.exists() else None


def save_state(jid, st):
    job_dir(jid).mkdir(parents=True, exist_ok=True)
    (job_dir(jid) / "state.json").write_text(json.dumps(st))


def parse_export(path):
    text = Path(path).read_text(errors="replace")
    out = []
    for m in re.finditer(r"===FUNC (\S+) (\S+)\n(.*?)===END", text, re.S):
        out.append({"address": m.group(1), "name": m.group(2), "code": m.group(3)})
    return out


def run_analysis(jid, binary):
    d = job_dir(jid)
    export = str(d / "export.txt")
    log = str(d / "analyze.log")
    env = dict(os.environ, JAVA_HOME=JAVA_HOME)
    (d / "proj").mkdir(parents=True, exist_ok=True)
    cmd = [
        str(HEADLESS),
        str(d / "proj"),
        "Proj" + jid[:8],
        "-import",
        str(binary),
        "-scriptPath",
        str(SCRIPT_DIR),
        "-postScript",
        "DecompileExport.java",
        export,
    ]
    st = load_state(jid)
    st["status"] = "running"
    save_state(jid, st)
    try:
        with open(log, "w") as lf:
            r = subprocess.run(
                cmd, stdout=lf, stderr=subprocess.STDOUT, timeout=1800, env=env
            )
        st = load_state(jid)
        if r.returncode == 0 and Path(export).exists():
            st["status"] = "done"
        else:
            st["status"] = "failed"
            st["error"] = f"analyzeHeadless exit {r.returncode}"
    except Exception as e:
        st = load_state(jid)
        st["status"] = "failed"
        st["error"] = str(e)
    save_state(jid, st)


CATEGORIES = {
    "exec": [
        "system",
        "popen",
        "execve",
        "execl",
        "CreateProcess",
        "ShellExecute",
        "WinExec",
    ],
    "memory": ["strcpy", "strcat", "sprintf", "vsprintf", "gets(", "memcpy", "alloca"],
    "network": ["socket", "connect", "bind(", "recv", "send(", "accept"],
    "file": [
        "fopen",
        "open(",
        "CreateFile",
        "ReadFile",
        "WriteFile",
        "unlink",
        "remove(",
    ],
    "crypto": ["crypt", "aes", "des_", "sha1", "sha256", "md5", "rand(", "srand"],
    "parse": ["parse", "decode", "xml", "json", "unmarshal", "deserialize"],
}


def need_done(jid):
    st = load_state(jid)
    if not st:
        raise ValueError(f"unknown job {jid}")
    if st["status"] != "done":
        raise ValueError(
            f"job {jid} status={st['status']} {st.get('error', '')}".strip()
        )
    return st


def tool_status(_):
    version = "unknown"
    props = Path("/opt/ghidra/Ghidra/application.properties")
    if props.exists():
        m = re.search(r"application\.version=(\S+)", props.read_text(errors="replace"))
        version = m.group(1) if m else version
    try:
        jv = subprocess.run(
            ["java", "-version"], capture_output=True, text=True, timeout=15
        ).stderr.splitlines()[0]
    except Exception:
        jv = "unavailable"
    return {
        "backend": "local-analyzeHeadless",
        "headless": str(HEADLESS),
        "headless_exists": HEADLESS.exists(),
        "ghidra_version": version,
        "java": jv,
        "java_home": JAVA_HOME,
        "jobs_dir": str(JOBS),
    }


def tool_analyze(a):
    path = Path(a["path"]).expanduser()
    if not path.is_file():
        raise ValueError(f"not a file: {path}")
    jid = uuid.uuid4().hex[:12]
    save_state(
        jid,
        {
            "status": "queued",
            "binary": str(path),
            "export": str(job_dir(jid) / "export.txt"),
        },
    )
    threading.Thread(target=run_analysis, args=(jid, path), daemon=True).start()
    return {"job_id": jid, "status": "running"}


def tool_job(a):
    st = load_state(a["job_id"])
    if not st:
        raise ValueError(f"unknown job {a['job_id']}")
    out = {"job_id": a["job_id"], "status": st["status"], "binary": st.get("binary")}
    if st["status"] == "failed":
        out["error"] = st.get("error", "")
    if st["status"] == "done":
        funcs = parse_export(st["export"])
        out["functions"] = len(funcs)
    return out


def tool_functions(a):
    st = need_done(a["job_id"])
    funcs = parse_export(st["export"])
    off, lim = int(a.get("offset", 0)), int(a.get("limit", 50))
    return {
        "total": len(funcs),
        "functions": [
            {"address": f["address"], "name": f["name"]} for f in funcs[off : off + lim]
        ],
    }


def norm_addr(x):
    return x.lower().removeprefix("0x").lstrip("0") or "0"


def tool_decompile(a):
    st = need_done(a["job_id"])
    want = norm_addr(str(a["address"]))
    for f in parse_export(st["export"]):
        if norm_addr(f["address"]) == want:
            code = f["code"]
            return {
                "address": f["address"],
                "name": f["name"],
                "code": code[:CLIP],
                "truncated": len(code) > CLIP,
            }
    raise ValueError(f"address not found: {a['address']}")


def tool_strings(a):
    st = need_done(a["job_id"])
    minlen = int(a.get("min_length", 6))
    off, lim = int(a.get("offset", 0)), int(a.get("limit", 100))
    cache = job_dir(a["job_id"]) / f"strings-{minlen}.txt"
    if not cache.exists():
        r = subprocess.run(
            ["strings", "-a", "-n", str(minlen), st["binary"]],
            capture_output=True,
            text=True,
            timeout=600,
        )
        cache.write_text(r.stdout)
    lines = cache.read_text(errors="replace").splitlines()
    page = lines[off : off + lim]
    return {
        "total": len(lines),
        "strings": page,
        "truncated_note": "narrow with min_length/offset"
        if len(lines) > off + lim
        else "",
    }


def tool_attack_surface(a):
    st = need_done(a["job_id"])
    band_min = {"low": 0, "medium": 1, "high": 3, "critical": 5}
    min_score = int(
        a.get("min_score") or band_min.get(str(a.get("band", "low")).lower(), 0)
    )
    lim = int(a.get("limit", 50))
    rows = []
    for f in parse_export(st["export"]):
        hay = f["name"] + "\n" + f["code"]
        cats = [c for c, kws in CATEGORIES.items() if any(k in hay for k in kws)]
        score = sum(hay.count(k) for c in cats for k in CATEGORIES[c])
        if score >= min_score and cats:
            band = (
                "critical"
                if score >= 5
                else "high"
                if score >= 3
                else "medium"
                if score >= 1
                else "low"
            )
            rows.append(
                {
                    "address": f["address"],
                    "name": f["name"],
                    "score": score,
                    "band": band,
                    "categories": cats,
                }
            )
    rows.sort(key=lambda r: -r["score"])
    return {"total": len(rows), "surfaces": rows[:lim]}


TOOLS = {
    "ghidra_status": (tool_status, "Headless backend health, Ghidra/Java versions."),
    "ghidra_analyze": (
        tool_analyze,
        "Start headless analysis of a binary path; returns {job_id,status}. Poll ghidra_job.",
    ),
    "ghidra_job": (tool_job, "Job status by job_id."),
    "ghidra_functions": (
        tool_functions,
        "List functions of a finished job: {job_id, offset, limit}.",
    ),
    "ghidra_decompile": (
        tool_decompile,
        "Decompiled C of one function by address: {job_id, address}.",
    ),
    "ghidra_strings": (
        tool_strings,
        "Printable strings of the binary: {job_id, min_length, offset, limit}.",
    ),
    "ghidra_attack_surface": (
        tool_attack_surface,
        "Functions ranked by heuristic score: {job_id, band, min_score, limit}. A prior, not a verdict.",
    ),
}
SCHEMAS = {
    "ghidra_status": {"type": "object", "properties": {}},
    "ghidra_analyze": {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    },
    "ghidra_job": {
        "type": "object",
        "properties": {"job_id": {"type": "string"}},
        "required": ["job_id"],
    },
    "ghidra_functions": {
        "type": "object",
        "properties": {
            "job_id": {"type": "string"},
            "offset": {"type": "integer"},
            "limit": {"type": "integer"},
        },
        "required": ["job_id"],
    },
    "ghidra_decompile": {
        "type": "object",
        "properties": {"job_id": {"type": "string"}, "address": {"type": "string"}},
        "required": ["job_id", "address"],
    },
    "ghidra_strings": {
        "type": "object",
        "properties": {
            "job_id": {"type": "string"},
            "min_length": {"type": "integer"},
            "offset": {"type": "integer"},
            "limit": {"type": "integer"},
        },
        "required": ["job_id"],
    },
    "ghidra_attack_surface": {
        "type": "object",
        "properties": {
            "job_id": {"type": "string"},
            "band": {"type": "string"},
            "min_score": {"type": "integer"},
            "limit": {"type": "integer"},
        },
        "required": ["job_id"],
    },
}


def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        method, rid, params = req.get("method"), req.get("id"), req.get("params") or {}
        if rid is None:
            continue
        if method == "initialize":
            send(
                {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "result": {
                        "protocolVersion": params.get("protocolVersion", "2025-03-26"),
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "ghidra-local", "version": "0.1.0"},
                    },
                }
            )
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": rid, "result": {}})
        elif method == "tools/list":
            send(
                {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "result": {
                        "tools": [
                            {"name": n, "description": d, "inputSchema": SCHEMAS[n]}
                            for n, (_, d) in TOOLS.items()
                        ]
                    },
                }
            )
        elif method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            try:
                result = TOOLS[name][0](args)
                send(
                    {
                        "jsonrpc": "2.0",
                        "id": rid,
                        "result": {
                            "content": [
                                {"type": "text", "text": json.dumps(result, indent=1)}
                            ]
                        },
                    }
                )
            except Exception as e:
                send(
                    {
                        "jsonrpc": "2.0",
                        "id": rid,
                        "result": {
                            "content": [{"type": "text", "text": f"error: {e}"}],
                            "isError": True,
                        },
                    }
                )
        else:
            send(
                {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "error": {"code": -32601, "message": f"method not found: {method}"},
                }
            )


if __name__ == "__main__":
    main()
