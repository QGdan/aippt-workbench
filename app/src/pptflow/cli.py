"""CLI and browser workbench share the same project services."""
import argparse
import json
import subprocess
import sys
from .runtime import runtime, doctor, init_project, write_json
from .contracts import load_project, export_schemas
from .compiler import build_project, render_project

def main(argv=None):
    parser = argparse.ArgumentParser(prog="pptflow")
    parser.add_argument("--runtime", help="Runtime JSON configuration")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("doctor")
    p.add_argument("--output")
    p = sub.add_parser("init")
    p.add_argument("--project", required=True)
    p.add_argument("--example", action="store_true")
    sub.add_parser("schemas")
    p=sub.add_parser('mcp',help='Serve PPT tools over stdio for a workbench-owned session')
    p.add_argument('--url',required=True)
    p=sub.add_parser('check',help='Reusable model-free PPTX/data/Office evidence checks')
    p.add_argument('--project',required=True)
    p.add_argument('--build')
    p.add_argument('--upstream',action='store_true',help='Also run the pinned PPT-master delivery checker')
    p.add_argument('--compare-build',help='Compare this earlier build with --build/latest using existing Office images')
    p.add_argument('--output',help='Save the same JSON report returned to stdout')
    p=sub.add_parser('agent',help='Use the running web workbench Agent and its configured models')
    p.add_argument('agent_action',choices=['start','status','resume','pause','cancel','extend','continue','deliverables'])
    p.add_argument('--url',default='http://127.0.0.1:8080/')
    p.add_argument('--project')
    p.add_argument('--run')
    p.add_argument('--request')
    p.add_argument('--request-id')
    p.add_argument('--additional-turns',type=int,default=8)
    p.add_argument('--wait',action='store_true')
    p=sub.add_parser('tasks',help='Inspect persisted workbench tasks')
    p.add_argument('--project',required=True)
    p.add_argument('--run')
    p.add_argument('--after',type=int,help='Return events after this sequence for --run')
    p = sub.add_parser("serve", help="Open one project in the local browser workbench")
    p.add_argument("--project", required=True)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--example", action="store_true", help="Start with the synthetic example")
    group.add_argument("--new", action="store_true", help="Start with an empty project's opening page")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--layouts", help="Use this layout catalog for planning and revisions")
    p.add_argument("--provider", help="Model provider configuration for AIPPT")
    p.add_argument("--projects-dir", help="Directory for projects created in the workbench")
    p = sub.add_parser("ingest")
    p.add_argument("--project", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--source-id", required=True)
    p.add_argument("--origin", required=True)
    p.add_argument("--selection")
    p.add_argument("--xparse-json")
    p.add_argument("--provider-pdf")
    p = sub.add_parser("model")
    p.add_argument("--project",required=True)
    p.add_argument("--provider",required=True)
    p.add_argument("--task",choices=['materials','plan','revise'],required=True)
    p.add_argument("--instruction",required=True)
    p.add_argument("--seed-plan")
    p.add_argument("--theme")
    p.add_argument("--layouts")
    p = sub.add_parser("run")
    p.add_argument("--project",required=True)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--input")
    group.add_argument("--resume")
    p = sub.add_parser("plan")
    p.add_argument("--project", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--theme")
    p.add_argument("--layouts")
    p = sub.add_parser("compose")
    p.add_argument("--project", required=True)
    p.add_argument("--content", required=True)
    p.add_argument("--theme")
    p.add_argument("--layouts")
    p = sub.add_parser("preview")
    p.add_argument("--project", required=True)
    p.add_argument("--build")
    p = sub.add_parser("revise")
    p.add_argument("--project", required=True)
    p.add_argument("--patch", required=True)
    p.add_argument("--layouts")
    p.add_argument("--dry-run", action="store_true")
    for command in ("convert-svg", "render-svg"):
        p = sub.add_parser(command)
        p.add_argument("--project", required=True)
        p.add_argument("--asset", required=True, help="SVG assetId in project.json")
        if command == "render-svg": p.add_argument("--edit-probe", action="store_true")
    for command in ("validate","build","render","audit"):
        p=sub.add_parser(command)
        p.add_argument("--project",required=True)
        if command in ("render","audit"): p.add_argument("--build")
        if command=="render": p.add_argument("--edit-probe",action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command=='mcp':
            from .mcp import serve_stdio
            serve_stdio(args.url)
            return 0
        if args.command=='agent':
            from .agent.client import run_client
            result=run_client(args)
        elif args.command=='check':
            from .checks import check_presentation
            result=check_presentation(args.project,build_id=args.build,upstream=args.upstream)
            if args.compare_build:
                from .checks import compare_builds
                result['comparison']=compare_builds(args.project,args.compare_build,args.build)
            if args.output:write_json(args.output,result)
        elif args.command == "serve":
            from .workbench import serve
            serve(args.project, runtime(args.runtime), args.port, args.example, args.layouts, new=args.new,
                  provider=args.provider, projects_dir=args.projects_dir)
            return 0
        elif args.command == "doctor":
            result = doctor(runtime(args.runtime))
            if args.output:
                write_json(args.output, result)
        elif args.command == "init":
            result = init_project(args.project, args.example)
        elif args.command=='tasks':
            from .agent.store import TaskStore
            store=TaskStore(runtime(args.runtime).get('agentStateDir'))
            if args.after is not None and not args.run:
                raise ValueError('--after requires --run')
            result=(dict(task=store.get(args.project,args.run),events=store.events(args.project,args.run,args.after or 0))
                    if args.run else dict(tasks=store.list(args.project)))
        elif args.command == "schemas":
            export_schemas()
            result={"status":"exported"}
        elif args.command == "ingest":
            from .ingest import ingest_project
            result=ingest_project(args.project,args.file,args.source_id,args.origin,args.selection,args.xparse_json,args.provider_pdf)
        elif args.command == "compose":
            from .layouts import compose_project
            result=compose_project(args.project,args.content,args.theme,args.layouts)
        elif args.command == "model":
            from .pipeline import model_task
            result=model_task(args.project,args.provider,args.task,args.instruction,args.seed_plan,args.theme,args.layouts)
        elif args.command == "run":
            from .pipeline import run_pipeline
            result=run_pipeline(args.project,runtime(args.runtime),args.input,args.resume)
        elif args.command == "plan":
            from .planning import plan_project
            result=plan_project(args.project,args.input,args.theme,args.layouts)
        elif args.command == "preview":
            from .preview import preview_project
            result=preview_project(args.project,runtime(args.runtime),args.build)
        elif args.command == "revise":
            from .revision import revise_project
            result=revise_project(args.project,args.patch,args.layouts,args.dry_run)
        elif args.command == "validate":
            spec=load_project(args.project)
            result={"status":"valid","slides":len(spec.deck.slides),"deckId":spec.deck.deckId}
        elif args.command == "convert-svg":
            from .adapters.svg import convert_svg
            result=convert_svg(args.project,args.asset,runtime(args.runtime))
        elif args.command == "render-svg":
            from .adapters.svg import render_svg
            result=render_svg(args.project,args.asset,runtime(args.runtime),args.edit_probe)
        elif args.command == "build":
            result=build_project(args.project,runtime(args.runtime))
        elif args.command == "render":
            result=render_project(args.project,runtime(args.runtime),args.build,args.edit_probe)
        elif args.command == "audit":
            from .audit import audit_project
            result=audit_project(args.project,args.build)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("status") in ("incomplete", "failed", "blocked", "needs_attention", "needs_visual_review", "needs_ocr", "needs_materials") else 0
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
