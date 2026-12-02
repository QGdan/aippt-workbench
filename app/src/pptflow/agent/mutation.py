"""Cross-process project serialization and recoverable multi-file publication."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from hashlib import sha256
import json
import os
from pathlib import Path
from threading import RLock, local
from uuid import uuid4

from ..runtime import read_json, write_json

operation = ContextVar("project_operation", default=None)
_registry = {}
_registry_lock = RLock()
_held = local()


class ProjectConflict(ValueError):
    pass


class EnvironmentBusy(ValueError):
    pass


class FileLease:
    """A non-blocking OS lock; an exited process releases it automatically."""
    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = path.open("a+b")
        try:
            if path.stat().st_size == 0:
                self.stream.write(b"0")
                self.stream.flush()
            self.stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.stream.close()
            raise ProjectConflict("项目或任务正在由另一个进程操作，请稍后重试") from exc

    def close(self):
        if not self.stream.closed:
            if os.name == "nt":
                import msvcrt
                self.stream.seek(0)
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream, fcntl.LOCK_UN)
            self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def digest(path):
    path = Path(path)
    return sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def target(root, relative):
    path = Path(relative)
    resolved = (root / path).resolve()
    if path.is_absolute() or not resolved.is_relative_to(root) or resolved == root:
        raise ProjectConflict("提交文件必须位于当前项目内")
    return resolved


@contextmanager
def project_lock(project):
    root = Path(project).resolve()
    if not (root/'project.json').is_file():
        raise ValueError('项目尚未初始化：'+str(root))
    key = os.path.normcase(str(root))
    with _registry_lock:
        lock = _registry.setdefault(key, RLock())
    with lock:
        held = getattr(_held, "projects", set())
        if key in held:
            yield root
            return
        lease = FileLease(root / ".pptflow.lock")
        _held.projects = held | {key}
        try:
            reconcile(root)
            yield root
        finally:
            _held.projects = held
            lease.close()


def project_write(function):
    @wraps(function)
    def guarded(project, *args, **kwargs):
        with project_lock(project):
            return function(project, *args, **kwargs)
    return guarded


def office_write(function):
    @wraps(function)
    def guarded(*args, **kwargs):
        if os.name != 'nt':
            return function(*args, **kwargs)
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
        kernel.CreateMutexW.restype=wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        kernel.ReleaseMutex.argtypes=[wintypes.HANDLE]
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=kernel.CreateMutexW(None,False,'Local\\PptflowOfficeRender')
        if not handle:
            raise OSError(ctypes.get_last_error(),'无法创建 Office 导图互斥量')
        acquired=False
        try:
            state=kernel.WaitForSingleObject(handle,0)
            if state not in (0,128):
                raise EnvironmentBusy('当前桌面会话已有 Office 导图任务，请稍后继续')
            acquired=True
            return function(*args,**kwargs)
        finally:
            if acquired:
                kernel.ReleaseMutex(handle)
            kernel.CloseHandle(handle)
    return guarded


def _install(root, folder, intent):
    # Validate every target before writing any; never overwrite an unrelated edit.
    for item in intent["files"]:
        if digest(target(root, item["path"])) not in (item["before"], item["after"]):
            raise ProjectConflict("提交遇到外部修改，请保留当前文件并检查：" + item["path"])
        if digest(folder / item["staged"]) != item["after"]:
            raise ProjectConflict("提交候选文件已变更：" + item["path"])
    from ..runtime import write_bytes
    for item in intent["files"]:
        path = target(root, item["path"])
        if digest(path) != item["after"]:
            write_bytes(path, (folder / item["staged"]).read_bytes())
    intent["status"] = "committed"
    write_json(folder / "intent.json", intent)


def reconcile(root):
    root = Path(root).resolve()
    for path in sorted((root / ".pptflow/commits").glob("*/intent.json")):
        intent = read_json(path)
        if intent["status"] == "prepared":
            _install(root, path.parent, intent)


def commit_project(project, before_token, candidate, files=None, result=None, *, update_manifest=False,editor_history=None):
    """Publish an authorized candidate and metadata; recovery finishes this intent."""
    from .collaboration import protect
    protect(candidate)
    root = Path(project).resolve()
    with project_lock(root):
        if digest(root / "project.json") != before_token:
            raise ProjectConflict("项目已更新，旧候选未发布；请基于当前版本重试")
        from ..contracts import Project
        candidate = Project.model_validate(candidate).model_dump(mode="json")
        writes = {"project.json": candidate, **(files or {})}
        history_file=root/'.pptflow/editor-history.json'
        if editor_history is None:
            editor_history=read_json(history_file) if history_file.is_file() else dict(past=[],future=[])
            if editor_history.get('currentToken')!=before_token:editor_history=dict(past=[],future=[])
            old=read_json(root/'project.json');snapshots={}
            for key,value in [('before',old),('after',candidate)]:
                name='.pptflow/editor-snapshots/'+sha256(encoded(value)).hexdigest()+'.json'
                snapshots[key]=name
                if not (root/name).is_file():writes[name]=value
            editor_history['past']=editor_history['past']+[snapshots]
            editor_history['future']=[]
        editor_history['currentToken']=sha256(encoded(candidate)).hexdigest()
        writes['.pptflow/editor-history.json']=editor_history
        if update_manifest and "manifest.json" not in writes:
            manifest = read_json(root / "manifest.json")
            manifest["lastRevision"] = candidate["deck"]["revision"]
            writes["manifest.json"] = manifest
        folder = root / ".pptflow/commits" / uuid4().hex
        folder.mkdir(parents=True)
        entries = []
        from ..runtime import write_bytes
        for index, (name, value) in enumerate(writes.items()):
            path = target(root, name)
            data = encoded(value)
            staged = f"{index:04d}.json"
            write_bytes(folder / staged, data)
            entries.append(dict(path=path.relative_to(root).as_posix(), staged=staged,
                                before=digest(path), after=sha256(data).hexdigest()))
        intent = dict(schemaVersion=1, status="prepared", operation=operation.get(),
                      beforeToken=before_token, afterToken=entries[0]["after"], files=entries,
                      result=result)
        write_json(folder / "intent.json", intent)
        _install(root, folder, intent)
        return intent


def committed_result(project, operation_id):
    for path in (Path(project) / ".pptflow/commits").glob("*/intent.json"):
        intent = read_json(path)
        if intent["status"] == "committed" and intent["operation"] == operation_id:
            return intent
    return None
