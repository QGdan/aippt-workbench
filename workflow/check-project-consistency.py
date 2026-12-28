"""Check versions and active app/workflow guides; --sync-readmes excludes archive content."""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
MARKER = '<!-- directory-inventory -->'
END = '<!-- /directory-inventory -->'
SKIP = {'node_modules', '__pycache__', '.git', '.pptflow', '.pytest_cache'}
OPAQUE = {'app/vendor/ppt-master', 'app/vendor/svg2pptx', 'app/agent-skills/upstream/ppt-master'}
PURPOSE = {
    'app': '工作台现行产品源码、资源入口与依赖声明；从根目录 start-aippt.ps1 启动。退役 SVG 资源的镜像归档不参与本目录正文索引维护。',
    'workflow': '现行维护脚本、业务样例和当前问题台账。退役模板样本脚本随资源归档，不作为当前命令；真实模型验证通过运行中工作台 API 调用内存连接。',
    'app/src/pptflow': 'Python 服务与 CLI：资料导入、规划、Agent 调度、PPT 制作、Office 导图和交付。入口 cli.py / workbench.py。',
    'app/src/pptflow/agent': '任务调度与工具执行；冻结 Skill 修订、追踪服务调用、维护项目事务和恢复状态。',
    'app/web': '工作台前端；页面与 API 状态、生成记录、模板、改稿和桌面编辑协同。',
    'app/node': 'Node 原生 PPT 编译与版式测量，供 Python 工具通过子进程调用。',
    'app/agent-skills': '项目内冻结 Skill / workflow 注册表；由 pptflow.agent.skills 加载，不是宿主全局 Skill。',
    'app/vendor': '固定上游代码。ppt-master 与 svg2pptx 保留原许可证与目录，不批量改写其内部说明。锁文件分别在各上游入口及 app/config。',
    'app/tests': '按功能保留的可复用测试；针对本次改动选择检查，不要求每轮全量回归。',
    'workflow/fixtures': '可移植的合成业务输入；复用输入不等于使用假模型。',
    'workflow/evidence': '保留当前结论和真实问题；完整旧轮次从 Git 历史查询。',
    'app/docs': '现行功能、API、驱动、配色与交付边界说明；历史成果保持原版本，退役 SVG 归档内部正文另行维护。',
    'app/config': '运行环境与服务配置模板。runtime.local.json 仅本机覆盖，不提交；SVG 路径相对配置文件解析。',
    'app/src/pptflow/adapters': '将 SVG、PPTX 等外部对象转换到原生 PPT 编译链，保留映射与资源。',
    'app/src/pptflow/planning': '资料读取、来源定位、对话大纲与整稿规划，由工作台策划 API 调用。',
    'app/src/pptflow/providers': '主模型与生图协议适配、流式输出及用量记录；连接来自工作台内存配置。',
    'app/src/pptflow/contracts': 'Pydantic 项目、元素、数据和构建契约，读写工具共用校验。',
    'app/src/pptflow/audit': 'PPT 包、图表与 Office 证据检查，供 CLI 和 ppt_check 共用。',
    'app/src/pptflow/revision': '限定改稿、候选与变更范围处理；复用对象映射和事务发布。',
    'app/src/pptflow/ingest': '资料解析为带来源与真实定位的结构化块，供策划和事实回查。',
    'app/src/pptflow/pipeline': '工作台任务和步骤持久化调度，模型与工具调用留有可恢复收据。',
    'app/node/compiler': 'PptxGenJS 原生对象写出，由 Python compiler.build_project 调用。',
    'app/node/preview': '离线浏览器预览生成；实际交付排版以 PowerPoint 导图为准。',
    'app/node/svg': 'SVG 度量与转换辅助，由 SVG 适配器调用。',
    'app/scripts': 'Office COM 导出、编辑回读及桌面集成；由 Python 工具调用，不连接业务模型。',
    'app/template-packs': '现行模板扩展入口。四套退役 SVG 包移入 archive 的原路径镜像，旧任务由宿主兼容读取；私有包另在 .aippt。',
    'app/web/template-library': '现行发布入口与上游版式参考。四套退役包的历史资产由宿主从镜像归档读取，旧 URL 维持；归档不生成正文索引。',
}
FILES = {
    'workbench.css': '工作台导航、编辑、策划、设置和运行控制的响应式样式。',
    'native_text_fit.py': '夸克原版的文字适配声明和执行。保留图层与字号，按原框换行并让出同组图像范围。',
    'library_tools.py': '按主题检索三库，核对完整原页与素材对象，固定选中的夸克原件和逐页映射。',
    'resources.js': 'PPT 资源库检索、旧编号追溯、原页换版与两类素材页回查。',
    'resources.css': '资源检索、预览、页码与原生证据的响应式布局。',
    'resource-terms.json': '资源检索受控词的中文显示名称，不改变封存记录。',
    'app.js': '网页启动、公共状态与 API 调用。', 'desktop.js': '桌面副本打开、同步保存和导入往返。',
    'outline.js': '资料沟通、逐页大纲与制作入口。', 'records.js': '生成记录、阶段工具服务和实际页图对照。',
    'templates.js': '模板浏览、预览、选型和驱动兼容提示。', 'progress.js': '任务进度、暂停恢复和已保存页面展示。',
    'settings.js': '模型、驱动、外观及方法设置。',
}


def owned_directories(root=ROOT):
    """Visit active app/workflow only; archive mirrors retain their own documentation."""
    for base in ('app', 'workflow'):
        for current, dirs, _ in os.walk(root / base, followlinks=False):
            path = Path(current)
            rel = path.relative_to(root).as_posix()
            dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.endswith('.egg-info')
                             and not (path / d).is_symlink() and not (path / d).is_junction()
                             and (path / d).relative_to(root).as_posix() not in OPAQUE)
            yield path


def guide(path):
    return next((p for p in path.iterdir() if p.name.lower() == 'readme.md'), path / 'README.md')


def description(path):
    name = path.name
    if name in FILES:
        return FILES[name]
    if path.suffix == '.md':
        text = path.read_text(encoding='utf-8-sig')
        heading = re.search(r'^#\s+(.+)', text, re.M)
        return heading.group(1).replace('|', '/') if heading else '使用说明、方法或约定。'
    if path.suffix == '.json':
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if isinstance(data, dict):
            label = data.get('description') or data.get('title')
            if isinstance(label, str):
                return label.splitlines()[0].replace('|', '/')
    if path.suffix == '.py':
        try:
            tree = ast.parse(path.read_text(encoding='utf-8-sig'))
            doc = ast.get_docstring(tree)
            if doc:
                return doc.splitlines()[0].replace('|', '/')
            exports = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and not n.name.startswith('_')]
            return '实现：' + '、'.join(exports[:6]) if exports else 'Python 模块初始化或共享声明。'
        except (ValueError, SyntaxError):
            return 'Python 源码。'
    return {'.json': '结构化配置、契约或数据；字段定义以文件为准。', '.md': '使用说明、方法或约定。',
            '.cjs': 'Node 工具或编译实现，由宿主脚本调用。', '.js': '浏览器界面与交互逻辑。',
            '.css': '界面样式。', '.html': '页面入口与结构。', '.ps1': 'PowerShell 启动或系统集成脚本。',
            '.svg': '可编辑矢量资源。', '.pptx': '原生 PowerPoint 资源。', '.csv': '合成业务数据。',
            '.txt': '文本输入或依赖列表。', '.toml': '包元数据与版本依赖声明。'}.get(path.suffix, '资源或配置文件。')


def inventory(path):
    rel = path.relative_to(ROOT).as_posix()
    version_link = Path(os.path.relpath(ROOT / 'app/pyproject.toml', path)).as_posix()
    lines = [MARKER, '', '## 目录、版本与调用', '', PURPOSE.get(rel, f'`{rel}` 的直接文件索引。功能边界由下列源码、配置和方法文件说明。'), '',
             f'产品版本统一读取 [pyproject.toml]({version_link})；本目录不另设产品版本。工作流与 Skill 修订独立管理。', '']
    for filename in ('skill.json', 'workflow.json', 'pack.json'):
        if (path / filename).is_file():
            data = json.loads((path / filename).read_text(encoding='utf-8'))
            lines += [f'独立元数据：`{filename}`，标识 `{data.get("skillId", data.get("workflowId", data.get("id", path.name)))}`，修订 `{data.get("revision", data.get("version", "见文件"))}`。', '']
            tools = data.get('tools') or data.get('allowedTools')
            if tools:
                lines += ['工具声明：`' + json.dumps(tools, ensure_ascii=False).replace('|', '/') + '`。', '']
    entries = []
    for item in sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
        if item.name in SKIP or item.name.lower() == 'readme.md' or item.name.endswith(('.pyc', '.local.json', '.egg-info')):
            continue
        if item.is_dir():
            if item.is_symlink() or item.is_junction() or item.relative_to(ROOT).as_posix() in OPAQUE:
                entries.append((f'`{item.name}/`', '外部依赖或锁定上游资源，沿用原说明及许可证；不生成内部索引。'))
            else:
                entries.append((f'[{item.name}/]({item.name}/{guide(item).name})', '子目录职责、文件与调用说明见入口。'))
        elif not item.name.startswith('.'):
            entries.append((f'[{item.name}]({item.name})', description(item)))
    lines += ['| 文件 / 目录 | 作用 |', '| --- | --- |'] + [f'| {name} | {desc} |' for name, desc in entries]
    lines += ['', '修改本目录后同步相关说明，并在项目根目录运行 `python -B -X utf8 workflow/check-project-consistency.py`。新增、删除或重命名文件后可用 `--sync-readmes` 更新此索引；不会改写手写说明。', '', END]
    return '\n'.join(lines)


def sync_readmes():
    """Refresh maintained blocks and the current method table without entering archive."""
    count = 0
    for path in owned_directories():
        file = guide(path)
        existing = file.read_text(encoding='utf-8-sig') if file.exists() else f'# {path.name}\n'
        generated = inventory(path)
        if MARKER in existing and END in existing:
            content = existing[:existing.index(MARKER)] + generated + existing[existing.index(END) + len(END):]
        else:
            content = existing.rstrip() + '\n\n' + generated + '\n'
        if not file.exists() or file.read_text(encoding='utf-8-sig') != content:
            file.write_text(content, encoding='utf-8', newline='\n')
        count += 1
    file=ROOT/'app/agent-skills/README.md';existing=file.read_text(encoding='utf-8-sig')
    start='<!-- current-workflow -->';end='<!-- /current-workflow -->';generated=workflow_overview(ROOT)
    if start in existing and end in existing:
        file.write_text(existing[:existing.index(start)]+generated+existing[existing.index(end)+len(end):],encoding='utf-8',newline='\n')
    return count


def workflow_overview(root):
    state=json.loads((root/'workflow/development-workflow.json').read_text(encoding='utf-8'))
    ref=state['defaultWorkflow'];name,revision=ref.rsplit('@',1)
    workflow=json.loads((root/f'app/agent-skills/workflows/{name}-v{revision}.json').read_text(encoding='utf-8'))
    lines=['<!-- current-workflow -->','',f'当前默认 [{ref}](workflows/{name}-v{revision}.json)。下表由工作流注册文件同步，历史方法保持原修订。','','| 阶段 | 当前方法 |','| --- | --- |']
    for stage in workflow['stages']:
        lines.append('| '+stage['stageId']+' | '+'、'.join('`'+ref+'`' for ref in stage['skills'])+' |')
    return '\n'.join(lines+['','<!-- /current-workflow -->'])


def check(root=ROOT):
    version = tomllib.loads((root / 'app/pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    read = lambda name: json.loads((root / name).read_text(encoding='utf-8'))
    init = (root / 'app/src/pptflow/__init__.py').read_text(encoding='utf-8')
    values = {'Python': re.search(r'__version__\s*=\s*[\'"]([^\'"]+)', init).group(1),
              'npm': read('app/package.json')['version'], 'npm lock': read('app/package-lock.json')['version'],
              'npm root': read('app/package-lock.json')['packages']['']['version'],
              'delivery': read('workflow/development-workflow.json')['version']}
    errors = [f'{name}: {value} != {version}' for name, value in values.items() if value != version]
    overview=(root/'app/agent-skills/README.md').read_text(encoding='utf-8-sig')
    if workflow_overview(root) not in overview:errors.append('当前 Skill 表与工作流不一致，运行 --sync-readmes')
    for name in ('README.md', '技术交接报告.md', '交付说明.md', 'AIPPT智能体技术实现文档.md'):
        text = (root / name).read_text(encoding='utf-8')
        if f'当前版本：{version}' not in text:
            errors.append(f'{name}: 缺少当前版本标识 {version}')
        current_workflow=read('workflow/development-workflow.json')['defaultWorkflow']
        if current_workflow not in '\n'.join(text.splitlines()[:5]):errors.append(f'{name}: 当前工作流与 {current_workflow} 不一致')
        for release in re.findall(r'dist/aippt-workbench-([0-9]+\.[0-9]+\.[0-9]+)', text):
            if release != version:
                errors.append(f'{name}: 当前发行路径版本 {release} != {version}')
    directories = list(owned_directories(root))
    for path in directories:
        file = guide(path)
        if not file.exists():
            errors.append(f'目录缺少 README: {path.relative_to(root)}')
        elif root == ROOT:
            content = file.read_text(encoding='utf-8-sig')
            expected = inventory(path)
            if MARKER not in content or END not in content or content[content.index(MARKER):content.index(END)+len(END)] != expected:
                errors.append(f'目录索引过期: {path.relative_to(root)} (运行 --sync-readmes)')
    config = read('app/config/runtime.example.json')
    if not (root / 'app/config' / config['svgVendor']).resolve().is_dir():
        errors.append('SVG 转换器示例路径不存在')
    workflow = read('workflow/development-workflow.json')
    registry = root / 'app/agent-skills'
    if registry.is_dir():
        skills = {}
        for file in registry.glob('*/skill.json'):
            skill = json.loads(file.read_text(encoding='utf-8'))
            skills[f"{skill['skillId']}@{skill['revision']}"] = file
        workflows = {}
        for file in (registry/'workflows').glob('*.json'):
            item = json.loads(file.read_text(encoding='utf-8'))
            workflows[f"{item['workflowId']}@{item['revision']}"] = item
        selected = workflows.get(workflow['defaultWorkflow'])
        if not selected:
            errors.append(f"默认工作流未注册: {workflow['defaultWorkflow']}")
        else:
            for stage in selected['stages']:
                for ref in stage['skills']:
                    if ref not in skills:
                        errors.append(f'当前工作流 Skill 修订不存在: {ref}')
    for key in ('document', 'architecture'):
        if not (root / workflow[key]).is_file():
            errors.append(f'工作流文档引用失效: {workflow[key]}')
    for name in workflow.get('evidence', []):
        if not (root / name).is_file():
            errors.append(f'当前证据不存在: {name}')
    docs = set(root.glob('*.md')) | set((root/'app/docs').glob('*.md')) | set((root/'workflow').glob('*.md'))
    docs.update(guide(path) for path in directories)
    for file in docs:
        if not file.is_file():
            continue
        content = file.read_text(encoding='utf-8-sig')
        for script in set(re.findall(r'workflow/[A-Za-z0-9_-]+\.(?:py|cjs|ps1)', content)):
            if not (root / script).is_file():
                errors.append(f'文档脚本入口失效: {file.relative_to(root)} -> {script}')
        for link in re.findall(r'\]\(([^)]+)\)', content):
            link = link.strip('<>').split('#')[0]
            if not link or re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', link):
                continue
            if not (file.parent / link).exists():
                errors.append(f'文档链接失效: {file.relative_to(root)} -> {link}')
    return dict(status='failed' if errors else 'passed', version=version, ownedDirectories=len(directories), errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sync-readmes', action='store_true')
    args = parser.parse_args()
    if args.sync_readmes:
        sync_readmes()
    result = check()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(bool(result['errors']))


if __name__ == '__main__':
    main()
