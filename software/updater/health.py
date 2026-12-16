"""Stable health gate, outside the tree updaterd swaps."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

sys.path.insert(0,str(Path(__file__).resolve().parent))
from control import json_socket,read_json

# Written by control.py (begin_mutation / recover) and bootstrap.py only while an install transaction runs.
MARKER='/run/microduck-updater/installing'
# robotd / padd identities recorded by the install preflight (tmpfs: gone after a reboot).
BASELINE='/run/microduck-updater/protected-services.json'
CURRENT='/opt/microduck/software/current'
RESOURCES='/opt/microduck/resources'

class Permanent(RuntimeError):
    """A failure that waiting cannot fix: nothing rewrites the robotd/padd baseline while a gate runs."""

def unit(name):
    output=subprocess.check_output(['/usr/bin/systemctl','show',name,'--property=LoadState,ActiveState,SubState,MainPID,InvocationID,ExecMainStartTimestampMonotonic'],text=True,timeout=4)
    values=dict(line.split('=',1) for line in output.splitlines() if '=' in line)
    if values.get('LoadState')!='loaded' or values.get('ActiveState')!='active' or values.get('SubState')!='running' or int(values.get('MainPID','0'))<=0:
        raise RuntimeError(name+' is not running and ready')
    return values

def identities(): return {name:unit(name) for name in ('robotd','padd')}

def healthy(installing=True):
    """installing=False (a status query outside an install): the robotd/padd baseline belongs to one install
    transaction and is not compared — after a reboot it does not exist, and a companion-driver install or a
    crash-restart legitimately gives robotd/padd new identities."""
    current=Path(CURRENT).resolve()
    metadata=json.loads((current/'suite-version.json').read_bytes())
    for name in ('microduck-studio','duck-echo'): unit(name)
    if installing:
        baseline=read_json(BASELINE)
        if not baseline: raise Permanent('robotd/padd process identities were not recorded')
        if identities()!=baseline: raise Permanent('robotd/padd process identities changed')
    with urlopen('http://127.0.0.1:8000/healthz',timeout=3) as response: studio=json.load(response)
    if studio.get('suite_version')!=metadata['version'] or studio.get('runtime_root')!=str(current):
        raise RuntimeError('Studio is still serving another release')
    with urlopen('http://127.0.0.1:8000/app.js',timeout=3) as response: data=response.read(2*1024*1024)
    if hashlib.sha256(data).hexdigest()!=metadata['files']['studio/web/app.js']:
        raise RuntimeError('Studio static content does not match current release')
    audio=json_socket('/run/duck-echo/control.sock',{'method':'status'})
    if (audio.get('ok') is not True or audio.get('status',{}).get('runtime_root')!=str(current)
        or audio.get('status',{}).get('voice_ready') is not True):
        raise RuntimeError('voice control is not ready on current release')
    resources=Path(RESOURCES)
    for name in ('resources-manifest.json','models/vosk-model-small-cn-0.22/am/final.mdl','asr-deps/vosk/__init__.py'):
        if not (resources/name).is_file(): raise RuntimeError('local speech resources are missing')
    return True

def wait_healthy(seconds):
    deadline=time.monotonic()+seconds
    while True:
        try: return healthy()
        except Permanent: raise
        except Exception:
            if time.monotonic()>=deadline: raise
            time.sleep(.5)

def probe(marker=MARKER):
    """The engine runs this file for two different questions and passes nothing to tell them apart:
    - the health gate after an install's swap: control.py's install marker exists → wait for the new Studio
      (about 10 s on ZERO 3W; the engine gives the probe 90 s);
    - every update.status: no marker → one quick check, because control.py waits only 5 s for update.status
      (issue #74: after a reboot the baseline was gone and every status took 80 s → 「暂时无法核对」)."""
    if Path(marker).exists(): return wait_healthy(80)
    return healthy(installing=False)

if __name__=='__main__':
    try: probe()
    except Exception as error:
        print('software health failed: '+str(error)[:400],file=sys.stderr); sys.exit(1)
