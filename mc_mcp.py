"""mc_mcp V1 local stdio MCP server. Python 3.12, standard library only."""
import copy
import json
from pathlib import Path
import re
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import launcher
RUNTIME = launcher.RUNTIME
VERSION = "1.0.0"
PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
INT = {"type": "integer"}
POS = {"type": "array", "items": INT, "minItems": 3, "maxItems": 3, "description": "Absolute [x,y,z]"}
CONTEXT = {
    "session": {"type": "string", "description": "Current session from mc_status"},
    "dimension": {"type": "string", "description": "Exact dimension from mc_status, e.g. minecraft:overworld"},
}
ID = {"id": {"type": "string", "description": "Exact preview or operation UUID"}}
def schema(props, required=None):
    return {"type":"object", "properties":props, "required":list(props) if required is None else required,
            "additionalProperties":False}

BOX = schema({"from":POS, "to":POS, "block":{"type":"string", "maxLength":512,
    "description":"Minecraft block state, e.g. minecraft:oak_log[axis=x]. No block entities or NBT."}},
    ["from","block"])
def spec(name, desc, fields=None, optional=(), write=False):
    props = {} if fields is None else {**CONTEXT, **fields}
    return {"name":name,"description":desc,
            "inputSchema":schema(props,[k for k in props if k not in optional]),
            "annotations":{"readOnlyHint":not write,"destructiveHint":write,"openWorldHint":False}}
PROJECT={"type":"string","pattern":"^"+launcher.PROJECT_PATTERN+"$","description":"Stable project key, e.g. SkyHarbor_V1"}
TOOLS = [
    {"name":"mc_open_project","description":"Only after the user explicitly requests mc_mcp for this task. Start the isolated client and create or reopen this project's void save. Never use for ordinary WorldEdit projects.",
     "inputSchema":schema({"project":PROJECT}),"annotations":{"readOnlyHint":False,"destructiveHint":False,"openWorldHint":False}},
    {"name":"mc_close_project","description":"Save and exit only the named isolated project with its exact session. Default after an authorized task unless asked to leave open.",
     "inputSchema":schema({"project":PROJECT,"session":CONTEXT["session"]}),"annotations":{"readOnlyHint":False,"destructiveHint":False,"openWorldHint":False}},
    spec("mc_status","Check the authorized mc_mcp project, world settings and session. Does not launch the game."),
    spec("mc_focus","Move only the isolated creative project player to load a work area. Omit y for distant areas to fly above build height. Optional y requires two empty, loaded blocks. Check mc_terrain before writing.",
         {"x":INT,"z":INT,"y":INT},("y",),write=True),
    spec("mc_terrain","Sample loaded surface columns. Returns z rows of x samples, surface heights and a block palette. At most 4096 samples.",
        {"x":INT,"z":INT,"width":{**INT,"minimum":1,"maximum":128},"depth":{**INT,"minimum":1,"maximum":128},
         "step":{**INT,"minimum":1,"maximum":32,"default":1}},("step",)),
    spec("mc_inspect","Count full block states in an inclusive loaded box of up to 65536 blocks. Use detail for exact cells up to 4096.",
         {"from":POS,"to":POS,"detail":{"type":"boolean","default":False}},("detail",)),
    spec("mc_preview","Dry-run up to 8192 inclusive, ordered boxes, 65536 total volume. From must be minimum. Omit to for one block. Last wins. Air mode fills only air. Replace can overwrite or clear. Review protected/occupied/overwrites before apply. Only the latest preview remains valid for 10 minutes.",
         {"boxes":{"type":"array","items":BOX,"minItems":1,"maxItems":8192},
          "mode":{"type":"string","enum":["air","replace"],"default":"air"}},("mode",)),
    spec("mc_apply","Commit an approved mc_preview id in creative mode. Skips conflicts. Check changed, skipped and remaining. Use mc_verify on returned operation id.",ID,write=True),
    spec("mc_verify","Compare all changed cells of a finished operation with the current world. Reports unloaded and conflicting cells.",ID),
    spec("mc_history","List the latest 30 local operations in this save and dimension. Finished entries can be verified or undone.",{}),
    spec("mc_undo","Undo one finished operation in creative mode by id. Skips unloaded and subsequently modified blocks. Returns a new operation id.",ID,write=True),
]
BY_NAME = {t["name"]:t for t in TOOLS}

def validate(obj, rule, path="args"):
    typ=rule["type"]
    if type(obj) is not {"array":list,"object":dict,"integer":int,"boolean":bool,"string":str}[typ]:
        raise ValueError(f"{path} expects {typ}")
    if "enum" in rule and obj not in rule["enum"]: raise ValueError(f"{path} invalid value")
    if typ=="object":
        if set(obj)-rule["properties"].keys(): raise ValueError(f"{path} unexpected field")
        for key in rule["required"]:
            if key not in obj: raise ValueError(f"Missing {path}.{key}")
        for key,val in obj.items(): validate(val,rule["properties"][key],f"{path}.{key}")
    if typ=="array":
        if not rule["minItems"]<=len(obj)<=rule["maxItems"]: raise ValueError(f"{path} invalid size")
        for i,val in enumerate(obj): validate(val,rule["items"],f"{path}[{i}]")
    if typ=="integer" and not rule.get("minimum",-2**31)<=obj<=rule.get("maximum",2**31-1):
        raise ValueError(f"{path} out of range")
    if typ=="string" and not 1<=len(obj)<=rule.get("maxLength",256):
        raise ValueError(f"{path} invalid length")

def call(tool, args):
    if tool not in BY_NAME: raise ValueError("Unknown tool")
    validate(args,BY_NAME[tool]["inputSchema"])
    if tool=="mc_open_project":
        return launcher.open_project(args["project"],lambda:call("mc_status",{}))
    if tool=="mc_close_project":
        return launcher.close_project(args["project"],args["session"])
    a=copy.deepcopy(args)
    if tool=="mc_preview":
        a["boxes"]=[b["from"]+b.get("to",b["from"])+[b["block"]] for b in a["boxes"]]
        a.setdefault("mode","air")
    if tool=="mc_terrain": a.setdefault("step",1)
    if tool=="mc_inspect": a.setdefault("detail",False)
    active=launcher.active()
    session=active["session"]
    if not re.fullmatch(r"[a-f0-9-]{36}",session): raise RuntimeError("Invalid session")
    if tool!="mc_status" and a["session"]!=session: raise RuntimeError("Session changed. Call mc_status again.")
    base=RUNTIME/session/uuid.uuid4().hex
    timeout=5 if tool=="mc_status" else 45
    data=json.dumps({"tool":tool,"args":a,"deadline":int((time.time()+timeout)*1000)},ensure_ascii=False).encode()
    if len(data)>2097152: raise ValueError("Request exceeds 2 MiB. Use a smaller batch.")
    tmp=base.with_suffix(".tmp")
    req=base.with_suffix(".req")
    reply=base.with_suffix(".req.reply")
    tmp.write_bytes(data)
    tmp.replace(req)
    until=time.monotonic()+timeout+1
    while time.monotonic()<until:
        if reply.exists():
            result=json.loads(reply.read_bytes())
            reply.unlink(missing_ok=True)
            if not result["ok"]: raise RuntimeError(result["error"])
            return result["result"]
        time.sleep(0.025)
    req.unlink(missing_ok=True)
    raise TimeoutError("MC did not respond. Check mc_status and mc_history before retrying any write.")

def rpc(message):
    if not isinstance(message,dict): return {"jsonrpc":"2.0","id":None,"error":{"code":-32600,"message":"Invalid request"}}
    if "id" not in message: return None
    response={"jsonrpc":"2.0","id":message["id"]}
    method=message.get("method")
    p=message.get("params") or {}
    if method=="initialize":
        protocol=p.get("protocolVersion")
        result={"protocolVersion":protocol if protocol in PROTOCOLS else PROTOCOLS[0],
                "capabilities":{"tools":{"listChanged":False}},
                "serverInfo":{"name":"mc_mcp","title":"mc_mcp V1","version":VERSION},
                "instructions":"Only when the user explicitly authorizes mc_mcp for this task, call mc_open_project with a stable project key. Check mc_status, preview writes, verify and log operation IDs. Save and exit with mc_close_project unless asked to leave it open."}
    elif method=="ping": result={}
    elif method=="tools/list": result={"tools":TOOLS}
    elif method=="tools/call":
        try:
            payload=call(p["name"],p.get("arguments",{}))
            result={"content":[{"type":"text","text":json.dumps(payload,ensure_ascii=False,separators=(',',':'))}],
                    "structuredContent":payload,"isError":False}
        except Exception as exc:
            result={"content":[{"type":"text","text":str(exc)}],"isError":True}
    else: return {**response,"error":{"code":-32601,"message":"Method not found"}}
    return {**response,"result":result}

def stdio():
    for line in sys.stdin.buffer:
        try: response=rpc(json.loads(line))
        except Exception:
            response={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Invalid JSON-RPC"}}
        if response is not None:
            sys.stdout.buffer.write((json.dumps(response,ensure_ascii=False,separators=(',',':'))+"\n").encode("utf-8"))
            sys.stdout.buffer.flush()

if __name__=="__main__":
    if len(sys.argv)==1: stdio()
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        try:
            arguments=json.loads(sys.stdin.buffer.read().decode('utf-8-sig')) if len(sys.argv)>2 and sys.argv[2]=="-" else {}
            print(json.dumps(call(sys.argv[1],arguments),ensure_ascii=False,indent=2))
        except Exception as exc:
            print(json.dumps({"error":str(exc)},ensure_ascii=False))
            sys.exit(1)
