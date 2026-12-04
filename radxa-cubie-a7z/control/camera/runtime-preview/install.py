from pathlib import Path
import subprocess,shutil,datetime
base=Path('/opt/a7z-camera-preview')
src=Path('/home/radxa/imx219-repair-20261203')
backup=Path('/root/imx219-install-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir()
def write(path,text):
 p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():shutil.copy2(p,backup/p.name)
 p.write_text(text);p.chmod(0o644)
def run(*args):subprocess.run(args,check=True)
base.mkdir(exist_ok=True)
if not (base/'venv').exists():
 assert (src/'venv/bin/python').exists()
 shutil.move(str(src/'venv'),str(base/'venv'))
 for p in (base/'venv/bin').iterdir():
  if p.is_file() and not p.is_symlink():
   data=p.read_bytes()
   if data.startswith(b'#!'):p.write_bytes(data.replace(str(src/'venv').encode(),str(base/'venv').encode()))
write(base/'camera_server.py',(src/'camera_server.py').read_text(encoding='utf-8-sig'))
write('/usr/local/sbin/a7z-camera-init.py',(src/'camera-init.py').read_text(encoding='utf-8-sig'))
dkms=Path('/usr/src/a7z-camera-runtime-1.0');dkms.mkdir(exist_ok=True)
for name in ('camera_runtime.c','overlay_blob.h','camera.dts','Makefile'):shutil.copy2(src/name,dkms/name)
write(dkms/'dkms.conf','''PACKAGE_NAME="a7z-camera-runtime"
PACKAGE_VERSION="1.0"
BUILT_MODULE_NAME[0]="camera_runtime"
DEST_MODULE_LOCATION[0]="/updates/dkms"
AUTOINSTALL="yes"
MAKE[0]="make -C /lib/modules/${kernelver}/build M=${dkms_tree}/${PACKAGE_NAME}/${PACKAGE_VERSION}/build modules"
CLEAN="make clean"
''')
if not Path('/var/lib/dkms/a7z-camera-runtime/1.0').exists():run('dkms','add','-m','a7z-camera-runtime','-v','1.0')
run('dkms','build','-m','a7z-camera-runtime','-v','1.0')
run('dkms','install','-m','a7z-camera-runtime','-v','1.0')
write('/etc/systemd/system/a7z-camera-init.service','''[Unit]
Description=Enable IMX219 CSI pipeline without boot overlay changes
After=systemd-modules-load.service
Before=a7z-camera-preview.service
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /usr/local/sbin/a7z-camera-init.py
RemainAfterExit=yes
[Install]
WantedBy=multi-user.target
''')
write('/etc/systemd/system/a7z-camera-preview.service','''[Unit]
Description=IMX219 preview for Microduck Studio port 8443
After=network.target a7z-camera-init.service
Requires=a7z-camera-init.service
[Service]
Type=simple
User=radxa
Group=radxa
SupplementaryGroups=video
WorkingDirectory=/var/lib/a7z-camera-preview
StateDirectory=a7z-camera-preview
Environment=HOME=/var/lib/a7z-camera-preview
Environment=PYTHONUNBUFFERED=1
ExecStart=/opt/a7z-camera-preview/venv/bin/python /opt/a7z-camera-preview/camera_server.py
Restart=on-failure
RestartSec=3
Nice=10
CPUWeight=20
MemoryMax=500M
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full
TimeoutStopSec=10
[Install]
WantedBy=multi-user.target
''')
run('systemctl','daemon-reload')
run('systemctl','enable','--now','a7z-camera-init.service','a7z-camera-preview.service')
print('Backup:',backup)
