import os, fcntl, ctypes, json, time
from pathlib import Path
class Msg(ctypes.Structure):
    _fields_ = [('addr',ctypes.c_ushort),('flags',ctypes.c_ushort),('len',ctypes.c_ushort),('buf',ctypes.c_void_p)]
class Data(ctypes.Structure):
    _fields_ = [('msgs',ctypes.POINTER(Msg)),('nmsgs',ctypes.c_uint)]
for attempt in range(50):
    if Path('/dev/i2c-7').exists(): break
    time.sleep(0.1)
fd=os.open('/dev/i2c-7',os.O_RDWR)
def read(reg):
    a=ctypes.create_string_buffer(bytes([reg])); b=ctypes.create_string_buffer(1)
    m=(Msg*2)(Msg(0x18,0,1,ctypes.addressof(a)),Msg(0x18,1,1,ctypes.addressof(b)))
    fcntl.ioctl(fd,0x0707,Data(m,2)); return b.raw[0]
def write(reg,val):
    a=ctypes.create_string_buffer(bytes([reg,val]))
    m=(Msg*1)(Msg(0x18,0,2,ctypes.addressof(a)))
    fcntl.ioctl(fd,0x0707,Data(m,1))
assert read(0)==0
p=Path('/var/lib/a7z-hat-mic/codec-before.json')
p.parent.mkdir(parents=True,exist_ok=True)
if not p.exists(): p.write_text(json.dumps({r:read(r) for r in range(110)},indent=2))
# I2S slave; BCLK=64fs, PLL J=32 P=1 R=1 gives CODEC_CLK=256fs.
# Right MIC2R ADC preserved; stereo DAC to PAM8406D through LOP outputs.
config=[(3,0x11),(102,0x22),(101,0),(4,128),(5,0),(6,0),(11,1),
        (2,0),(7,0x0a),(8,0),(9,0),(10,0),(17,255),(18,240),
        (19,120),(22,124),(15,128),(16,40),(26,0),(29,0),(3,0x91),
        (43,0x98),(44,0x98),(41,0),(82,0x80),(92,0x80),
        (37,0xc0),(86,0x09),(93,0x09),(43,24),(44,24)]
for r,v in config: write(r,v)
actual={r:read(r) for r,v in config}
assert all((actual[r] & (15 if r == 11 else 0xfd if r in (86,93) else 255)) == v for r,v in dict(config).items()), (actual, dict(config))
print(json.dumps(actual))
os.close(fd)
