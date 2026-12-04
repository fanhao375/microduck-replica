import asyncio,json,time,hashlib
from pathlib import Path
import aiohttp
from aiortc import RTCPeerConnection,RTCConfiguration,RTCSessionDescription

async def once(index):
 pc=RTCPeerConnection(RTCConfiguration(iceServers=[]));got=asyncio.Event();frames=[]
 @pc.on('track')
 def track(t):
  async def receive():
   try:
    for i in range(12):
     frame=await asyncio.wait_for(t.recv(),15)
     frames.append((frame.width,frame.height,frame.pts))
     if i==11:
      out=Path('/home/radxa/imx219-repair-20261203/received-%d.ppm'%index)
      rgb=frame.reformat(format='rgb24');plane=rgb.planes[0];data=bytes(plane)
      packed=b''.join(data[y*plane.line_size:y*plane.line_size+rgb.width*3] for y in range(rgb.height))
      out.write_bytes(('P6\n%d %d\n255\n'%(rgb.width,rgb.height)).encode()+packed)
      print('FRAME',index,frame.width,frame.height,'sha256',hashlib.sha256(packed).hexdigest(),flush=True)
    got.set()
   except Exception as e:print('RECEIVE ERROR',repr(e),flush=True);got.set()
  asyncio.create_task(receive())
 try:
  async with aiohttp.ClientSession() as session:
   async with session.ws_connect('http://127.0.0.1:8443') as ws:
    sid=None
    while not got.is_set():
     try:event=await asyncio.wait_for(ws.receive(),1)
     except asyncio.TimeoutError:continue
     if event.type!=aiohttp.WSMsgType.TEXT:raise RuntimeError(str(event))
     m=json.loads(event.data)
     if m['type']=='welcome':await ws.send_json({'type':'list'})
     elif m['type']=='list':await ws.send_json({'type':'startSession','peerId':m['producers'][0]['id']})
     elif m['type']=='sessionStarted':sid=m['sessionId']
     elif m['type']=='peer' and 'sdp' in m:
      await pc.setRemoteDescription(RTCSessionDescription(**m['sdp']))
      await pc.setLocalDescription(await pc.createAnswer())
      await ws.send_json({'type':'peer','sessionId':sid,'sdp':{'type':'answer','sdp':pc.localDescription.sdp}})
     else:print('MESSAGE',m,flush=True)
    assert len(frames)==12,frames
    assert len({f[2] for f in frames})==12,frames
    print('PASS session',index,'decoded',len(frames),'frames',flush=True)
    await ws.send_json({'type':'endSession','sessionId':sid})
 finally:await pc.close()
async def main():
 for i in range(2):
  await asyncio.wait_for(once(i),45)
  await asyncio.sleep(3)
asyncio.run(main())
