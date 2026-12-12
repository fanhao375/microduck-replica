from pathlib import Path
import subprocess,re
w=Path('/home/radxa/imx219-repair-20261203'); w.mkdir(exist_ok=True)
def run(*a):return subprocess.run(a,check=True,capture_output=True,text=True).stdout
s=run('dtc','-I','dtb','-O','dts','/boot/dtbo/cubie-a7a-radxa-camera-8m-219.dtbo.disabled')
# Keep only the first VIN capture endpoint; one physical sensor is attached.
for n in (14,15,16):
 start=s.index('\tfragment@%d {'%n); end=s.index('\n\t};',start)+5
 s=s[:start]+s[start:end].replace('status = "okay"','status = "disabled"')+s[end:]
(w/'camera.dts').write_text(s)
run('dtc','-I','dts','-O','dtb','-o',str(w/'camera.dtbo'),str(w/'camera.dts'))
b=(w/'camera.dtbo').read_bytes()
(w/'overlay_blob.h').write_text('static unsigned char overlay_blob[] = {'+','.join(str(x) for x in b)+'};\n')
(w/'camera_runtime.c').write_text('''#include <linux/module.h>
#include <linux/init.h>
#include <linux/of.h>
#include "overlay_blob.h"
static int overlay_id = -1;
static int __init camera_runtime_init(void) {
 int ret=of_overlay_fdt_apply(overlay_blob,sizeof(overlay_blob),&overlay_id);
 pr_info("a7z_camera_runtime: apply result %d overlay %d\\n",ret,overlay_id);
 return ret;
}
module_init(camera_runtime_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("A7Z single IMX219 runtime overlay; reboot restores tree");
''')
(w/'Makefile').write_text('obj-m += camera_runtime.o\n')
print(run('make','-C','/lib/modules/'+run('uname','-r').strip()+'/build','M='+str(w),'modules'))
print('Built only; not loaded')
print(run('apt-cache','policy','gstreamer1.0-tools'))
p=Path('/opt/robot/feetech-ft5-r5/mediad').read_bytes()
for key in (b'MEDIAD_VIN',b'vin-gst18',b'en-awisp'):
 print(key.decode(),key in p)
