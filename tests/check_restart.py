"""Run the production updater against an isolated copy on Windows CI."""
from pathlib import Path
import tempfile, hashlib, subprocess, sys, os, shutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from update20 import restart_env, UPDATE_SCRIPT

with tempfile.TemporaryDirectory(prefix='APC update ') as tmp:
    path=Path(tmp)/'APC Lighting Manager.exe'
    download=Path(tmp)/'download.exe'
    shutil.copyfile('dist/APC_Lighting_Manager.exe',download)
    path.write_bytes(b'old version')
    os.environ.update(_PYI_APPLICATION_HOME_DIR=str(Path(tmp)/'_MEI_deleted'),
                      _PYI_ARCHIVE_FILE=str(path),_PYI_PARENT_PROCESS_LEVEL='1')
    env=restart_env()
    assert env['PYINSTALLER_RESET_ENVIRONMENT']=='1'
    assert not any(key.startswith('_PYI_') for key in env)
    env.update(APC_UPDATE_NEW=str(download),APC_UPDATE_EXE=str(path),
               APC_UPDATE_HASH=hashlib.sha256(download.read_bytes()).hexdigest(),
               APC_UPDATE_PROCESS='Pro2.exe',APC_UPDATE_PID='2147483646')
    # Run the final launch in headless mode too, avoiding a live MIDI session.
    script=UPDATE_SCRIPT.replace('    Start-Process -FilePath $p -WorkingDirectory', '    $restart=Start-Process -ArgumentList "--self-test" -Wait -PassThru -FilePath $p -WorkingDirectory')
    script=script.replace('    Add-Type -AssemblyName System.Windows.Forms','    throw $msg')
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script+'\nexit $restart.ExitCode'],env=env,check=True,timeout=90)
    assert Path(str(path)+'.bak').read_bytes()==b'old version'
    assert hashlib.sha256(path.read_bytes()).hexdigest()==env['APC_UPDATE_HASH']
    assert not download.exists()
    print('Onefile restart, replacement and backup OK')
