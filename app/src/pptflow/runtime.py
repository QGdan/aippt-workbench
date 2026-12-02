"""Resolve external tools through one configuration, without starting Office."""
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

APP = Path(__file__).resolve().parents[2]

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def write_json(path, data):
    write_bytes(path, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

def write_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(4):
            try:
                temporary.replace(path)
                break
            except PermissionError as exc:
                # Windows readers may briefly hold the target without FILE_SHARE_DELETE.
                if getattr(exc, 'winerror', None) not in (5, 32, 33) or attempt == 3:
                    raise
                time.sleep(.01 * (2 ** attempt))
    finally:
        temporary.unlink(missing_ok=True)

def sha256(path):
    from hashlib import sha256 as digest
    return digest(Path(path).read_bytes()).hexdigest()

def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8",
                          errors="replace", check=True, **kwargs)

def runtime(path=None):
    config_path = Path(path).resolve() if path else APP / "config/runtime.local.json"
    if path and not config_path.is_file():
        raise ValueError("Runtime configuration not found: " + str(config_path))
    if not config_path.exists():
        config_path = APP / "config/runtime.example.json"
    config = read_json(config_path)
    for key in ("node", "powershell"):
        resolved = shutil.which(config[key])
        if resolved:
            config[key] = resolved
    if not config.get("edge"):
        candidate = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe"
        config["edge"] = str(candidate) if candidate.exists() else None
    config["svgVendor"] = str((config_path.parent / config["svgVendor"]).resolve())
    if config.get("nodeModules"):
        config["nodeModules"] = str((config_path.parent / config["nodeModules"]).resolve())
    if config.get('agentStateDir'):
        config['agentStateDir']=str((config_path.parent/config['agentStateDir']).resolve())
    if config.get('skillRegistry'):
        config['skillRegistry']=str((config_path.parent/config['skillRegistry']).resolve())
    config["python"] = sys.executable
    return config

def doctor(config):
    checks = {}
    checks["python"] = {"version": sys.version.split()[0], "path": sys.executable, "available": True}
    import sqlite3
    checks['sqlite'] = dict(version=sqlite3.sqlite_version,available=True,scope='persistent local tasks')
    for name in ("pydantic", "lxml", "Pillow", "openpyxl"):
        try:
            checks[name] = {"version": importlib.metadata.version(name), "available": True}
        except importlib.metadata.PackageNotFoundError:
            checks[name] = {"available": False}
    for name in ("node", "powershell"):
        try:
            result = run([config[name], "--version"], timeout=20)
            checks[name] = {"path": config[name], "version": result.stdout.strip(), "available": True}
        except (OSError, subprocess.SubprocessError) as exc:
            checks[name] = {"available": False, "error": str(exc)}
    try:
        result = run([config["node"], "-e", "const p=require('pptxgenjs');console.log(new p().version)"], cwd=APP, timeout=20)
        version = result.stdout.strip()
        checks["pptxgenjs"] = {"version": version, "available": version == "4.0.1"}
    except (OSError, subprocess.SubprocessError) as exc:
        checks["pptxgenjs"] = {"available": False, "error": str(exc)}
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    checks["fonts"] = {"family": config["fontFamily"], "files": [str(fonts / n) for n in config["fontFiles"]],
                       "available": all((fonts / n).is_file() for n in config["fontFiles"])}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "PowerPoint.Application/CLSID".replace("/", "\\")) as key:
            clsid = winreg.QueryValue(key, None)
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "CLSID\\" + clsid + "\\LocalServer32") as key:
            server = winreg.QueryValue(key, None)
        checks["powerpoint"] = {"available": True, "registeredServer": server}
    except (ImportError, OSError) as exc:
        checks["powerpoint"] = {"available": False, "error": str(exc)}
    checks["edge"] = {"path": config["edge"], "available": bool(config["edge"] and Path(config["edge"]).is_file()), "requiredForM1": False}
    vendor = Path(config["svgVendor"])
    checks["svgVendor"] = {"path": str(vendor), "available": (vendor / "scripts/svg_to_pptx/pptx_builder.py").is_file(), "requiredForM1": False}
    required = ("python", "node", "powershell", "pydantic", "lxml", "Pillow", "openpyxl", "pptxgenjs", "fonts", "powerpoint")
    return {"status": "ready" if all(checks[k]["available"] for k in required) else "incomplete",
            "checks": checks, "scope": "M1 environment; Office version and rendering verified during render"}

def init_project(project, example=False):
    project = Path(project).resolve()
    if (project / "manifest.json").exists():
        raise ValueError("Project already initialized: " + str(project))
    if project.exists() and any(project.iterdir()):
        raise ValueError("Initialize an empty directory to preserve existing files: " + str(project))
    for name in ("sources", "docir", "assets", "revisions", "builds"):
        (project / name).mkdir(parents=True, exist_ok=True)
    if example:
        shutil.copytree(APP / "examples/minimal-project", project, dirs_exist_ok=True)
    write_json(project / "manifest.json", {"schemaVersion": 1, "currentBuild": None, "builds": []})
    return {"status": "initialized", "project": str(project), "example": example}
