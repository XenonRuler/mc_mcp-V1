"""End-to-end test through MCP stdio. Restricted to the isolated client in work/."""
import json, shutil, subprocess, sys, time
from pathlib import Path

here=Path(__file__).resolve().parent
work=here/'work'
qa=work/"qa"
qa.mkdir(exist_ok=True,parents=True)
items=["build.py","mc_mcp.py","launcher.py","mc_mcp-1.0.0+1.21.11.jar"]
if (here/"mc_mcp.local.json").exists():
    items.append("mc_mcp.local.json")
elif (qa/"mc_mcp.local.json").exists():
    raise RuntimeError("Remove the stale work/qa/mc_mcp.local.json configuration")
for item in items:
    if not (qa/item).is_file() or (qa/item).read_bytes()!=(here/item).read_bytes():
        if (qa/"runtime/active.json").is_file():
            raise RuntimeError("Close previous QA client before changing builds")
        shutil.copyfile(here/item,qa/item)
server=subprocess.Popen([sys.executable,"-I","-B",str(qa/"mc_mcp.py")],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
counter=0
def rpc(method,params={}):
    global counter
    counter+=1
    message=dict(jsonrpc='2.0',method=method,params=params)
    if not method.startswith('notifications/'): message['id']=counter
    server.stdin.write(json.dumps(message).encode()+b'\n')
    server.stdin.flush()
    if 'id' in message:
        answer=json.loads(server.stdout.readline())
        assert answer['id']==counter,answer
        return answer['result']
ctx={}
def call(name,kwargs={},error=False):
    start=time.monotonic()
    result=rpc('tools/call',{'name':'mc_'+name,'arguments':{**ctx,**kwargs}})
    assert result['isError']==error,result
    data=result['content'][0]['text'] if error else result['structuredContent']
    print(f"{name:8} {time.monotonic()-start:.3f}s",str(data)[:350],flush=True)
    return data

def test():
    hello=rpc('initialize',{'protocolVersion':'2025-11-25','clientInfo':{'name':'mc-mcp-test','version':'1'},'capabilities':{}})
    assert hello['protocolVersion']=='2025-11-25'
    rpc('notifications/initialized')
    assert len(rpc('tools/list')['tools'])==11
    call("open_project", {"project":"VoidQA_V1"})
    status=call("status")
    assert status['voidFlat'] and status['peaceful'] and status['flying']
    assert not any(status[k] for k in ('weatherCycle','raining','thundering','mobSpawning'))
    call("open_project", {"project":"VoidQA_V2"}, True)
    call("close_project", {"session":"stale","project":"VoidQA_V1"}, True)
    if status['world']!='VoidQA_V1' or status['folder']!='VoidQA_V1' or not status['creative']:
        raise RuntimeError("Only allowed on isolated VoidQA_V1")
    ctx.update({k:status[k] for k in ('dimension','session')})
    saved=qa/'restart.json'
    if '--restore' in sys.argv:
        old=json.loads(saved.read_text())
        assert status['session']!=old['session']
        call('history')
        assert call('verify',{'id':old['id']})['matching']==old.get('count',3)
        undone=call('undo',{'id':old['id']})
        assert undone['changed']==old.get('count',3)
        assert call('verify',{'id':undone['id']})['matching']==old.get('count',3)
        print('RESTART PASS')
        return
    call('history',{'session':'old'},True)
    call('history',{'dimension':'minecraft:the_nether'},True)
    area={'from':[0,-50,0],'to':[63,-35,63]}
    stone={**area,'block':'minecraft:stone'}
    for bad in [{**stone,'block':'minecraft:chest'},{**stone,'to':[64,-35,63]},
                {**stone,'block':'minecraft:stone{ignored:1}'},{'from':[200000,1,1],'block':'minecraft:dirt'}]:
        call('preview',{'boxes':[bad]},True)
    assert call('terrain',dict(x=0,z=0,width=4,depth=4))['surfaceY'][0][0] is None
    assert call('preview',{'boxes':[{'from':[0,80,0],'block':'minecraft:stone'}]})['protected']==1
    plan=call('preview',{'boxes':[stone]})
    assert plan['changes']==65536
    assert call('inspect',area)['counts']=={'minecraft:air':65536}
    first=call('apply',{'id':plan['id']})
    assert first['changed']==65536 and first['skipped']==0
    call('apply',{'id':plan['id']},True)
    assert call('verify',{'id':first['id']})['matching']==65536
    assert call('inspect',area)['counts']=={'minecraft:stone':65536}
    assert call('terrain',dict(x=0,z=0,width=1,depth=1))['surfaceY']==[[-35]]
    single={'from':[0,-50,0],'block':'minecraft:oak_log[axis=x]'}
    diff=call('preview',{'boxes':[single],'mode':'replace'})
    assert diff['overwrites']==1
    other=call('apply',{'id':diff['id']})
    assert call('verify',{'id':first['id']})['different']==1
    undo=call('undo',{'id':first['id']})
    assert undo['changed']==65535 and undo['skipped']==1
    assert call('verify',{'id':undo['id']})['matching']==65535
    assert call('inspect',area)['counts']=={'minecraft:air':65535,'minecraft:oak_log[axis=x]':1}
    assert call('undo',{'id':other['id']})['changed']==1
    assert call('undo',{'id':first['id']})['changed']==1
    assert call('inspect',area)['counts']=={'minecraft:air':65536}
    print('BATCH AND CONFLICT PASS')
    if '--save' in sys.argv:
        plan=call('preview',{'boxes':[{**single,'to':[2,-50,0]}]})
        pending=call('apply',{'id':plan['id']})
        assert pending['changed']==3
        saved.write_text(json.dumps({**ctx,'id':pending['id']}))

try: test()
finally:
    if ctx:
        session=ctx["session"]
        ctx.clear()
        call("close_project",{"project":"VoidQA_V1","session":session})
    server.stdin.close()
    server.wait(timeout=5)
