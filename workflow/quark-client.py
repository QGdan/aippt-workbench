"""Run the separately installed official CLI; never read its account/token configuration."""
from pathlib import Path
import argparse,json,os,secrets,subprocess,time



def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--session-input',required=True);parser.add_argument('command',nargs=argparse.REMAINDER);args=parser.parse_args()
    if not args.command:parser.error('Specify the official CLI command')
    root=Path(__file__).resolve().parents[1];state=root/'.aippt/quark-client';state.mkdir(parents=True,exist_ok=True)
    file=state/'session.json'
    if not file.exists():file.write_text(json.dumps(dict(id=str(int(time.time()))+'-'+secrets.token_hex(3))),encoding='utf-8')
    session=json.loads(file.read_text(encoding='utf-8'))['id'];cli=Path.home()/'.codex/skills/quarkclouddrive/scripts/quark-drive.cjs'
    if not cli.is_file():raise ValueError('先安装官方quarkclouddrive Skill和CLI；本脚本不会读取或导入浏览器Cookie')
    values=[*args.command,'--session-input',args.session_input,'--session-id',session]
    command=['node',str(cli),*values]
    env=os.environ.copy()
    node_options=env.get('NODE_OPTIONS','').strip()
    if '--use-system-ca' not in node_options.split():
        env['NODE_OPTIONS']=(node_options+' --use-system-ca').strip()
    result=subprocess.run(command,capture_output=True,cwd=state,env=env)
    # Official business output is NDJSON; account configuration belongs to the official CLI.
    output=result.stdout.decode('utf-8',errors='replace')
    print(output,end='')
    if result.returncode and not output.strip():raise RuntimeError('Official CLI exited without a business result; verify the configured runtime')
    raise SystemExit(result.returncode)


if __name__=='__main__':main()
