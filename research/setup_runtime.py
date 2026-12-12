"""Install a project-local official npm carrier to avoid Windows bundled-exe addon paths."""
import hashlib
import json
import os
import subprocess
import urllib.request
import zipfile
from pathlib import Path

from .common import ROOT, write

NODE='v24.24.0'
DSH='0.2.3-alpha.3'


def main():
    if os.name != 'nt':
        raise SystemExit('This workaround is for Windows only; Linux can use the SDK bundled carrier')
    runtime=ROOT/'.runtime';runtime.mkdir(exist_ok=True)
    name=f'node-{NODE}-win-x64'
    archive=runtime/(name+'.zip')
    base=f'https://nodejs.org/dist/{NODE}/'
    with urllib.request.urlopen(base+'SHASUMS256.txt',timeout=60) as response:
        lines=response.read().decode().splitlines()
    expected=next(line.split()[0] for line in lines if line.split()[-1]==archive.name)
    if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest()!=expected:
        with urllib.request.urlopen(base+archive.name,timeout=180) as response:
            archive.write_bytes(response.read())
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=expected:
        raise ValueError('Node archive checksum mismatch')
    node_root=runtime/name
    if not (node_root/'node.exe').exists():
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                if not (runtime/member.filename).resolve().is_relative_to(runtime.resolve()):
                    raise ValueError('Unsafe archive path')
            z.extractall(runtime)
    prefix=runtime/'dsh-npm'
    env=os.environ.copy();env['PATH']=str(node_root)+os.pathsep+env.get('PATH','')
    command=[str(node_root/'node.exe'),str(node_root/'node_modules/npm/bin/npm-cli.js'),
             'install','--prefix',str(prefix),'--cache',str(runtime/'npm-cache'),
             '--no-audit','--no-fund',f'@deepseek-ai/dsh@{DSH}']
    subprocess.run(command,env=env,check=True)
    cli=prefix/'node_modules/@deepseek-ai/dsh/lib/bin.js'
    if not cli.is_file():raise ValueError('Official npm CLI not found after install')
    write(runtime/'harness-launch.json',{'carrier':'official-npm-with-project-local-node',
          'node_version':NODE,'node_zip_sha256':expected,'dsh_version':DSH,
          'argv':[str(node_root/'node.exe'),str(cli)]})
    print('Installed official npm carrier; global Node and Python unchanged.')


if __name__=='__main__':main()
