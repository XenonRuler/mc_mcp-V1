"""Read the local installation and optionally rebuild the Fabric mod from source."""
import json
import os
from pathlib import Path
import subprocess
import zipfile

BASE = Path(__file__).resolve().parent
WORK = BASE / "work"
CONFIG = BASE / "mc_mcp.local.json"
MOD = "mc_mcp-1.0.0+1.21.11.jar"
API = "fabric-api-0.141.3+1.21.11.jar"
DEFAULT_INSTANCE = "1.21.11-Fabric 0.19.1"
DEFAULT_MC = Path(os.environ.get("APPDATA", Path.home())) / ".minecraft"
DEFAULT_JDK = DEFAULT_MC / "runtime" / "java-runtime-epsilon"


def get_paths(settings):
    mc = Path(settings.get("minecraft", DEFAULT_MC)).expanduser()
    version = settings.get("instance", DEFAULT_INSTANCE)
    if not isinstance(version, str) or not version or Path(version).name != version or version in (".", ".."):
        raise ValueError("instance must be a folder name directly under versions/")
    home = Path(settings.get("java_home") or os.environ.get("MC_MCP_JDK") or DEFAULT_JDK)
    if not mc.is_absolute() or not home.is_absolute():
        raise ValueError("minecraft and java_home must be absolute paths")
    return mc, mc / "versions" / version, home / "bin"


def load_settings():
    if CONFIG.is_file():
        return json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    return {}


MC, INSTANCE, JDK = get_paths(load_settings())
CACHE = INSTANCE / ".fabric"


def libraries(mc=MC, instance=INSTANCE):
    meta = json.loads((instance / (instance.name + ".json")).read_text(encoding="utf-8-sig"))
    for item in meta["libraries"]:
        group, name, version, *classifier = item["name"].split(":")
        if classifier and classifier != ["natives-windows"]:
            continue
        filename = "-".join([name, version] + classifier) + ".jar"
        path = mc / "libraries" / group.replace(".", "/") / name / version / filename
        if path.is_file():
            yield path
        elif not item.get("rules"):
            raise FileNotFoundError(path)


def check_installation(mc, instance, jdk, check_mod=True):
    meta_file = instance / (instance.name + ".json")
    required = [
        meta_file, instance / (instance.name + ".jar"), instance / "mods" / API,
        jdk / "javaw.exe", jdk.parent / "release",
    ]
    if check_mod:
        required.append(BASE / MOD)
    for file in required:
        if not file.is_file():
            raise FileNotFoundError(file)
    properties = (jdk.parent / "release").read_text(encoding="utf-8").splitlines()
    java = next((x.split("=", 1)[1].strip('"') for x in properties if x.startswith("JAVA_VERSION=")), "")
    if not java or int(java.split(".")[0]) < 21:
        raise ValueError("Java 21 or later required")
    meta = json.loads(meta_file.read_text(encoding="utf-8-sig"))
    names = {item["name"] for item in meta.get("libraries", [])}
    if not {"net.fabricmc:intermediary:1.21.11", "net.fabricmc:fabric-loader:0.19.1"} <= names:
        raise ValueError("Expected a complete HMCL profile for Minecraft 1.21.11 + Fabric Loader 0.19.1")
    index = mc / "assets" / "indexes" / (str(meta["assets"]) + ".json")
    if not index.is_file():
        raise FileNotFoundError(index)
    count = len(list(libraries(mc, instance)))
    return java, count


def compile_jar():
    check_installation(MC, INSTANCE, JDK, check_mod=False)
    src = BASE / "fabric"
    out = WORK / "classes"
    out.mkdir(parents=True, exist_ok=True)
    for file in out.rglob("*.class"):
        file.unlink()
    client = CACHE / "remappedJars/minecraft-1.21.11-0.19.1/client-intermediary.jar"
    for file in (JDK / "javac.exe", client):
        if not file.is_file():
            raise FileNotFoundError(file)
    jars = [client, *libraries(), *(CACHE / "processedMods").glob("fabric-*.jar")]
    arg = WORK / "javac.args"
    cp = ";".join(f.as_posix() for f in jars)
    arg.write_text('-classpath "' + cp + '"\n', encoding="utf-8")
    subprocess.run([
        JDK / "javac.exe", "-J-Dfile.encoding=UTF-8", "--release", "21", "-encoding", "UTF-8",
        "-proc:none", "@" + str(arg), "-d", out, *sorted(src.glob("*.java")),
    ], check=True)
    temp = WORK / MOD
    with zipfile.ZipFile(temp, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(src / "fabric.mod.json", "fabric.mod.json")
        for file in sorted(out.rglob("*.class")):
            archive.write(file, file.relative_to(out))
    temp.replace(BASE / MOD)
    print("Built", BASE / MOD)


if __name__ == "__main__":
    compile_jar()
