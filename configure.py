"""Validate local game files before saving an optional, untracked configuration."""
import argparse
import json
from pathlib import Path
import sys

from build import CONFIG, DEFAULT_INSTANCE, DEFAULT_JDK, DEFAULT_MC, check_installation, get_paths


def prompt(label, default):
    answer = input(f"{label} [{default}]: ").strip().strip('"')
    return answer or str(default)


def main():
    parser = argparse.ArgumentParser(description="Configure mc_mcp V1 for Windows and HMCL.")
    parser.add_argument("--check", action="store_true", help="Only check the current settings")
    parser.add_argument("--minecraft", help="Absolute path to the HMCL .minecraft folder")
    parser.add_argument("--instance", help="Folder name in .minecraft/versions")
    parser.add_argument("--java-home", help="Java home, containing bin/javaw.exe")
    args = parser.parse_args()
    if sys.platform != "win32" or sys.version_info < (3, 12):
        parser.error("Windows and Python 3.12+ are required.")
    supplied = (args.minecraft, args.instance, args.java_home)
    if args.check and any(supplied):
        parser.error("--check uses the current settings. Run without --check to configure.")
    if not args.check and any(supplied) and not all(supplied):
        parser.error("Supply all three paths, or omit all three for interactive setup.")
    try:
        current = json.loads(CONFIG.read_text(encoding="utf-8-sig")) if CONFIG.is_file() else {}
        if args.check:
            settings = current
        else:
            root = args.minecraft or prompt("HMCL .minecraft", current.get("minecraft", DEFAULT_MC))
            version = args.instance or prompt("Instance folder name", current.get("instance", DEFAULT_INSTANCE))
            home = args.java_home or prompt("Java home", current.get("java_home", DEFAULT_JDK))
            settings = {"minecraft": str(Path(root).expanduser()), "instance": version,
                        "java_home": str(Path(home).expanduser())}
        mc, instance, jdk = get_paths(settings)
        java, libraries = check_installation(mc, instance, jdk)
        if not args.check:
            temp = CONFIG.with_suffix(".tmp")
            temp.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temp.replace(CONFIG)
            print("Saved", CONFIG)
        print(f"OK | Java {java} | {libraries} libraries | {instance.name}")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"Configuration check failed: {exc}\nSee docs/INSTALL.md.\n")


if __name__ == "__main__":
    main()
