"""Read-only startup/source identity; never include provider settings or credentials."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path

from . import __version__
from .runtime import APP


def source_snapshot(app=APP):
    app = Path(app)
    files = set()
    for directory, suffixes in {
        'src': {'.py'}, 'web': {'.js', '.css', '.html'},
        'node': {'.js', '.cjs'}, 'scripts': {'.ps1'},
        'schemas': {'.json'}, 'agent-skills': {'.json', '.md'},
    }.items():
        for file in (app / directory).rglob('*'):
            relative = file.relative_to(app)
            if file.is_file() and file.suffix in suffixes and '__pycache__' not in relative.parts and relative.parts[:2] != ('agent-skills', 'upstream'):
                files.add(file)
    for name in ('pyproject.toml', 'package.json', 'package-lock.json',
                 'config/runtime.example.json', 'config/runtime.local.json', 'config/resource-terms.json',
                 'template-packs/green-gold-photo.json', 'template-packs/blue-gold-sail-foreground.json',
                 'config/svg-vendor.lock.json', 'vendor/ppt-master/vendor-lock.json'):
        if (app / name).is_file(): files.add(app / name)
    hashes = {file.relative_to(app).as_posix(): sha256(file.read_bytes()).hexdigest() for file in sorted(files)}
    digest = sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    return hashes, digest


class RuntimeIdentity:
    def __init__(self, project, port, app=APP):
        self.app = Path(app).resolve()
        self.hashes, self.digest = source_snapshot(self.app)
        self.started = datetime.now(timezone.utc).isoformat()
        self.project, self.port = str(Path(project).resolve()), port

    def report(self, project):
        current, digest = source_snapshot(self.app)
        changed = sorted(name for name in self.hashes.keys() | current.keys() if self.hashes.get(name) != current.get(name))
        return dict(version=__version__, processId=os.getpid(), port=self.port,
                    startedAt=self.started, sourceRoot=str(self.app),
                    mainProjectRoot=self.project, projectRoot=str(Path(project).resolve()),
                    startupFingerprint=self.digest, currentFingerprint=digest,
                    sourceFiles=len(self.hashes), changedSinceStart=changed,
                    note='启动时源码快照与当前文件比较；不代表业务流程已执行。历史任务继续使用各自冻结快照。')
