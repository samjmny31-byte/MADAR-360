"""Per-user, side-by-side installer for the MADAR Windows training client."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

def install(test_root=None):
    if os.name!='nt' or sys.version_info<(3,12):
        raise RuntimeError('Windows and Python 3.12 or later are required.')
    rust=shutil.which('rustc')
    if not rust:raise RuntimeError('Install the Rust MSVC toolchain and its build tools first.')
    sources=Path(__file__).resolve().parent.parent
    home=test_root or Path(os.environ['LOCALAPPDATA'])/'MADAR360-Trial'
    home.mkdir(exist_ok=True)
    if home.is_symlink() or home.is_junction():raise RuntimeError('Use a local application directory.')
    # No directory in Workspaces is opened by setup. Each app build has a private environment.
    build=Path(tempfile.mkdtemp(prefix='Client-',dir=home))
    print('New training client:',build)
    app=build/'source'/'server'
    shutil.copytree(sources/'server',app,ignore=shutil.ignore_patterns('__pycache__','*.sqlite*','*.pem','*.db','*.env','.git','*data','*.key'))
    subprocess.run([sys.executable,'-I','-m','venv',build/'runtime'],check=True)
    py=build/'runtime'/'Scripts'/'python.exe'
    subprocess.run([py,'-I','-m','pip','install','--only-binary=:all:','-r',app/'requirements.txt'],check=True)
    exe=build/'MADAR360.exe'
    subprocess.run([rust,'--edition=2021','-C','opt-level=s',sources/'windows'/'launcher.rs','-o',exe],check=True)
    subprocess.run([exe,'--self-test'],timeout=180,check=True)
    if test_root is not None:
        print('Installation rehearsal passed.')
        return
    shortcut="""
$ErrorActionPreference='Stop'
$desktop=[Environment]::GetFolderPath('Desktop')
$path=Join-Path $desktop 'MADAR 360 Trial.lnk'
if(Test-Path -LiteralPath $path){$path=Join-Path $desktop ("MADAR 360 "+(Split-Path -Leaf $env:MADAR_BUILD)+'.lnk')}
if(Test-Path -LiteralPath $path){throw 'An existing shortcut will not be replaced'}
$s=(New-Object -ComObject WScript.Shell).CreateShortcut($path)
$s.TargetPath=Join-Path $env:MADAR_BUILD 'MADAR360.exe'
$s.WorkingDirectory=$env:MADAR_BUILD
$s.Description='MADAR 360 - local training workspace'
$s.Save()
"""
    ps=Path(os.environ['SystemRoot'])/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    subprocess.run([ps,'-NoProfile','-NonInteractive','-Command',shortcut],env=dict(os.environ,MADAR_BUILD=str(build)),check=True)
    print('Self-test passed. A new desktop shortcut is ready.')

if __name__=='__main__':
    if sys.argv[1:]==['--test-install']:
        with tempfile.TemporaryDirectory() as folder:install(Path(folder))
    elif not sys.argv[1:]:install()
    else:raise SystemExit('Usage: install.py [--test-install]')
