"""Per-project template overlays and per-run scratch space. Never register production inputs globally."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

_project = ContextVar('presentation_project',default=None)
_run = ContextVar('presentation_run',default=None)


@contextmanager
def production_scope(root,run_id=None):
    root=Path(root).resolve()
    if run_id and (Path(run_id).name!=run_id or run_id in ('.','..')):raise ValueError('任务目录无效')
    project_token=_project.set(root)
    run_token=_run.set(root/'ai-runs'/run_id if run_id else None)
    try:
        yield
    finally:
        _run.reset(run_token)
        _project.reset(project_token)


def local_folders():
    """Explicitly prepared local packs can be used by later runs in this project only."""
    root=_project.get();run=_run.get()
    if root is None:return ()
    paths=tuple(base/'adaptations' for base in (run,root) if base is not None)
    if any(not path.resolve().is_relative_to(root) for path in paths):raise ValueError('适配目录不属于当前文稿')
    return paths


def local_output():
    folders=local_folders()
    if not folders:return None
    folder=folders[0]
    folder.mkdir(exist_ok=True,parents=True)
    return folder


def scratch(fallback):
    run=_run.get()
    folder=run/'tmp' if run else Path(fallback)
    if run and not folder.resolve().is_relative_to(_project.get()):raise ValueError('临时目录不属于当前文稿')
    folder.mkdir(exist_ok=True,parents=True)
    return folder

