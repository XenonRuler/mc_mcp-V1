"""Explicit, local Windows project launcher. Importing this module never starts Minecraft."""
from contextlib import contextmanager
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid
from build import API, BASE, INSTANCE, JDK, MC, MOD, check_installation, libraries

GAME=BASE/"instance"
RUNTIME=BASE/"runtime"
SAVES=GAME/"saves"
ACTIVE=RUNTIME/"active.json"
LAUNCH=RUNTIME/"launch.json"
LOG=RUNTIME/"client.log"
MARKER="mc_mcp V1 isolated instance"
PROJECT_PATTERN=r"[A-Za-z][A-Za-z0-9_-]{0,63}"

def local(path):
    if path.is_symlink() or path.is_junction() or path.resolve()!=path.absolute():
        raise ValueError(f"Refusing redirected path: {path}")
    return path

def read(path):
    return json.loads(local(path).read_text(encoding="utf-8"))

def write(path, obj):
    local(path)
    tmp=path.with_suffix("."+uuid.uuid4().hex+".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")
    tmp.replace(path)

@contextmanager
def exclusive(path):
    local(path)
    with path.open("a+b") as f:
        f.seek(0)
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        try: yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def running():
    if not (RUNTIME/"client.lock").exists(): return False
    try:
        with exclusive(RUNTIME/"client.lock"): return False
    except PermissionError: return True

def active():
    if not ACTIVE.is_file() or not running():
        raise RuntimeError("mc_mcp V1 未启动。仅在本次任务明确授权后使用 mc_open_project。")
    data=read(ACTIVE)
    request=read(LAUNCH)
    if any(request[k]!=data[k] for k in ("ticket","project")):
        raise RuntimeError("Unmatched project session")
    return data

def validate_project(name):
    if (not re.fullmatch(PROJECT_PATTERN,name)
        or re.fullmatch(r"CON|NUL|PRN|AUX|COM[0-9]|LPT[0-9]",name,re.I)):
        raise ValueError("Use a project key like SkyHarbor_V1 (ASCII letter then letters, digits, _ or -, max 64).")

def provision():
    local(GAME)
    marker=local(GAME/"mc_mcp.instance")
    if not GAME.exists():
        GAME.mkdir()
        marker.write_text(MARKER,encoding="utf-8")
    if not marker.is_file() or marker.read_text(encoding="utf-8")!=MARKER:
        raise RuntimeError("Refusing an unmanaged game directory")
    mods=local(GAME/"mods")
    for folder in (SAVES,mods,RUNTIME/"projects"):
        local(folder).mkdir(exist_ok=True)
    for other in mods.iterdir():
        if other.name not in {API,MOD}:
            raise RuntimeError(f"Unexpected mod in dedicated instance: {other.name}. No changes made.")
    for src in (INSTANCE/"mods"/API,BASE/MOD):
        dest=local(mods/src.name)
        if not dest.exists() or dest.read_bytes()!=src.read_bytes():
            tmp=local(mods/(src.name+".new"))
            shutil.copyfile(src,tmp)
            tmp.replace(dest)
    options=local(GAME/"options.txt")
    if not options.exists():
        options.write_text("version:4671\npauseOnLostFocus:false\nonboardAccessibility:false\n"
            "renderDistance:12\nsimulationDistance:5\nmaxFps:40\nsoundCategory_master:0.0\n"
            "fullscreen:false\nlang:zh_cn\n",encoding="utf-8")

def check_save(project):
    validate_project(project)
    save=local(SAVES/project)
    entry=local(RUNTIME/"projects"/(project+".json"))
    if entry.exists():
        meta=read(entry)
        if meta["project"]!=project: raise RuntimeError("Project name is case-sensitive")
        if not save.exists() and meta.get("created"):
            raise RuntimeError("Registered project save is missing. Restore it before continuing.")
    elif save.exists():
        raise RuntimeError("This save is not registered as an mc_mcp project")
    else:
        write(entry,{"project":project,"created":False})
    if save.exists() and not local(save/"level.dat").is_file():
        raise RuntimeError("Incomplete save. Will not overwrite an existing folder.")
    return not save.exists()

def spawn(project, ticket, create):
    meta=json.loads((INSTANCE/(INSTANCE.name+".json")).read_text(encoding="utf-8-sig"))
    args=[JDK/"javaw.exe","-Xms512M","-Xmx4096M","-Dfile.encoding=UTF-8",
          "-Djava.net.preferIPv4Stack=true","-Dmc_mcp.project="+project,"-Dmc_mcp.ticket="+ticket,
          "-Dmc_mcp.create="+str(create).lower(),"--enable-native-access=ALL-UNNAMED",
          "-cp",";".join(map(str,[*libraries(),INSTANCE/(INSTANCE.name+".jar")])),
          "net.fabricmc.loader.impl.launch.knot.KnotClient","--disableMultiplayer","--username","MC_Architect",
          "--uuid","6e9dc180308f46bba110b798302ea32e","--accessToken","0",
          "--version","1.21.11","--gameDir",str(GAME),"--assetsDir",str(MC/"assets"),
          "--assetIndex",str(meta["assets"]),"--width","1100","--height","670"]
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(("JAVA_TOOL_OPTIONS","_JAVA_OPTIONS","JDK_JAVA_OPTIONS","FABRIC_"))}
    with local(LOG).open("wb") as log:
        return subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
            cwd=GAME,env=env,close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW)

def open_project(project,status):
    validate_project(project)
    local(RUNTIME).mkdir(exist_ok=True)
    with exclusive(RUNTIME/"operation.lock"):
        if running():
            current=active()
            if current["project"]!=project:
                raise RuntimeError(f"Project {current['project']} already active. Close it explicitly first.")
            return checked_status(project,status(),False,True)
        check_installation(MC, INSTANCE, JDK)
        provision()
        create=check_save(project)
        ticket=uuid.uuid4().hex
        if ACTIVE.exists(): local(ACTIVE).unlink()
        write(LAUNCH,dict(project=project,ticket=ticket,create=create))
        p=spawn(project,ticket,create)
        end=time.monotonic()+100
        last="Waiting for integrated server"
        try:
            while time.monotonic()<end:
                if p.poll() is not None: raise RuntimeError(f"Client exited {p.returncode}. See {LOG}")
                if ACTIVE.exists():
                    try:
                        info=status()
                        if info["creative"] and info["flying"]:
                            info=checked_status(project,info,create,False)
                            write(RUNTIME/"projects"/(project+".json"),dict(project=project,created=True))
                            return info
                    except (RuntimeError,OSError) as error:
                        last=str(error)
                time.sleep(.35)
            raise TimeoutError(f"Startup timed out. {last}. Check {LOG}")
        except BaseException:
            if p.poll() is None: (RUNTIME/(ticket+".close")).touch()
            raise

def checked_status(project,info,created,reused):
    if (not all(info[k]==project for k in ("project","world","folder")) or
        info["dimension"]!="minecraft:overworld" or not info["creative"] or not info["voidFlat"] or
        not info["peaceful"] or any(info[k] for k in ("mobSpawning","weatherCycle","raining","thundering"))):
        raise RuntimeError(f"Project settings do not match. No building permitted: {info}")
    return {**info,"save":str(SAVES/project),"created":created,"alreadyOpen":reused}

def close_project(project,session):
    validate_project(project)
    if not RUNTIME.is_dir(): raise RuntimeError("No active project")
    with exclusive(RUNTIME/"operation.lock"):
        current=active()
        if current["project"]!=project or current["session"]!=session:
            raise RuntimeError("Wrong project or stale session. Refusing close.")
        ticket=current["ticket"]
        if not re.fullmatch("[a-f0-9]{32}",ticket): raise RuntimeError("Invalid launch ticket")
        close=RUNTIME/(ticket+".close")
        stopped=RUNTIME/(ticket+".stopped")
        close.touch()
        until=time.monotonic()+80
        while running() and time.monotonic()<until: time.sleep(.25)
        if running(): raise TimeoutError("Still saving. Never force-close the Java process.")
        save=SAVES/project
        if not stopped.is_file() or stopped.read_text(encoding="utf-8")!=project or not (save/"level.dat").is_file():
            raise RuntimeError("Clean shutdown not confirmed. Inspect client.log.")
        for f in (close,stopped,ACTIVE,LAUNCH): f.unlink(missing_ok=True)
        return {"project":project,"saved":True,"closed":True,"save":str(save)}
