from pathlib import Path
import subprocess

def run(*args):subprocess.run(args,check=True)
if Path('/dev/video0').exists():raise SystemExit(0)
# VIN must probe after the overlay, including CSI route properties.
run('modprobe','-r','vin_v4l2')
if not Path('/sys/module/camera_runtime').exists():run('modprobe','camera_runtime')
run('modprobe','imx219')
run('modprobe','vin_v4l2')
if not Path('/dev/video0').exists():raise RuntimeError('IMX219 did not create /dev/video0')
