"""IMX219-only LAN preview adapter for the existing Studio CameraLink protocol.
No robot control connection. One active viewer; capture stops with its session.
"""
import asyncio, contextlib, fractions, json, logging, os, time, uuid
from aiohttp import web, WSMsgType
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from aiortc.mediastreams import MediaStreamError
from aiortc.sdp import candidate_from_sdp
from av import VideoFrame

WIDTH, HEIGHT, FPS = 960, 720, 15
LOG = logging.getLogger('imx219')
META = {'kind':'microduck','release':'a7z-imx219-adapter-20261203','api_version':1}
PIPELINE = ['/usr/bin/gst-launch-1.0','-q','v4l2src','device=/dev/video0','io-mode=mmap',
 'en-awisp=1','en-largemode=0','do-timestamp=true','!',
 'video/x-raw,format=RGB,width=1280,height=960,framerate=30/1,pixel-aspect-ratio=1/1','!',
 'rawvideoparse','format=bgr','width=1280','height=960','framerate=30/1',
 'use-sink-caps=false','disable-passthrough=true','colorimetry=sRGB','!',
 'videorate','drop-only=true','!','video/x-raw,format=BGR,framerate=15/1','!',
 'videoconvert','!','videoscale','add-borders=true','!',
 f'video/x-raw,format=I420,width={WIDTH},height={HEIGHT},framerate={FPS}/1,pixel-aspect-ratio=1/1',
 '!','fdsink','fd=3','sync=false']

class CameraTrack(VideoStreamTrack):
 def __init__(self):
  super().__init__(); self.proc=None; self.reader=None; self.queue=asyncio.Queue(maxsize=1)
  self.started=time.monotonic(); self.frames=0
 async def pump(self):
  try:
   self.proc=await asyncio.create_subprocess_exec('/bin/sh','-c',
    'exec 3>&1; exec 1>&2; exec "$@"','vin-capture',*PIPELINE,
    stdout=asyncio.subprocess.PIPE,limit=WIDTH*HEIGHT*2)
   while True:
    raw=await asyncio.wait_for(self.proc.stdout.readexactly(WIDTH*HEIGHT*3//2),8)
    if self.queue.full():self.queue.get_nowait()
    self.queue.put_nowait(raw)
  except asyncio.CancelledError:raise
  except Exception:
   LOG.exception('Capture failed')
   if self.queue.full():self.queue.get_nowait()
   self.queue.put_nowait(None)
 async def recv(self):
  if self.readyState!='live':raise MediaStreamError
  if self.reader is None:self.reader=asyncio.create_task(self.pump())
  raw=await self.queue.get()
  if raw is None:raise MediaStreamError
  frame=VideoFrame(WIDTH,HEIGHT,'yuv420p'); offset=0
  for plane in frame.planes:
   size=plane.width*plane.height
   data=raw[offset:offset+size]; offset+=size
   if plane.line_size!=plane.width:
    data=b''.join(data[i:i+plane.width]+bytes(plane.line_size-plane.width) for i in range(0,size,plane.width))
   plane.update(data)
  frame.pts=int((time.monotonic()-self.started)*90000);frame.time_base=fractions.Fraction(1,90000)
  self.frames+=1
  return frame
 async def close(self):
  self.stop()
  if self.reader:
   self.reader.cancel()
   with contextlib.suppress(asyncio.CancelledError):await self.reader
  if self.proc and self.proc.returncode is None:
   self.proc.terminate()
   try:await asyncio.wait_for(self.proc.wait(),3)
   except asyncio.TimeoutError:self.proc.kill();await self.proc.wait()
  LOG.info('Capture closed after %d frames',self.frames)

class Preview:
 def __init__(self):self.owner=None;self.sockets=set()
 async def handle(self,request):
  if len(self.sockets)>=8:raise web.HTTPServiceUnavailable()
  ws=web.WebSocketResponse(heartbeat=20,max_msg_size=256*1024)
  await ws.prepare(request);self.sockets.add(ws)
  pc=None;track=None;sid=None;ice_count=0
  try:
   await ws.send_json({'type':'welcome','peerId':str(uuid.uuid4())})
   async for event in ws:
    if event.type!=WSMsgType.TEXT:continue
    msg=json.loads(event.data)
    if not isinstance(msg,dict):raise ValueError('Expected object')
    kind=msg.get('type')
    if kind=='list':
     await ws.send_json({'type':'list','producers':[{'id':'a7z-imx219','meta':META}]})
    elif kind=='startSession' and not pc:
     if self.owner is not None or msg.get('peerId')!='a7z-imx219':
      await ws.send_json({'type':'sessionRejected','reason':'Camera is busy'});continue
     self.owner=ws;sid=str(uuid.uuid4());track=CameraTrack()
     pc=RTCPeerConnection(RTCConfiguration(iceServers=[]));pc.addTrack(track)
     channel=pc.createDataChannel('media')
     @channel.on('message')
     def rpc(data):
      try:
       if not isinstance(data,str) or len(data)>65536:return
       req=json.loads(data)
       if req.get('method')=='media.video':
        channel.send(json.dumps({'jsonrpc':'2.0','id':req.get('id'),'result':
         {'width':WIDTH,'height':HEIGHT,'rotate':90,'source':'camera'}}))
      except (ValueError,AttributeError):pass
     @pc.on('connectionstatechange')
     async def changed():
      if pc.connectionState in ('failed','closed'):await ws.close()
     await ws.send_json({'type':'sessionStarted','sessionId':sid,'peerId':'a7z-imx219'})
     await pc.setLocalDescription(await pc.createOffer())
     await ws.send_json({'type':'peer','sessionId':sid,'sdp':{'type':'offer','sdp':pc.localDescription.sdp}})
    elif kind=='peer' and pc and msg.get('sessionId')==sid:
     if 'sdp' in msg:
      sdp=msg['sdp']
      if sdp.get('type')!='answer' or len(sdp.get('sdp',''))>131072:raise ValueError('Invalid answer')
      await pc.setRemoteDescription(RTCSessionDescription(sdp=sdp['sdp'],type='answer'))
     elif msg.get('ice'):
      ice_count+=1
      if ice_count>256:raise ValueError('Too many candidates')
      ice=msg['ice'];value=ice.get('candidate','')
      if len(value)>8192:raise ValueError('Invalid ICE')
      if value:
       candidate=candidate_from_sdp(value.removeprefix('candidate:'))
       candidate.sdpMLineIndex=ice.get('sdpMLineIndex',0)
       await pc.addIceCandidate(candidate)
    elif kind=='endSession':break
  except Exception:
   LOG.exception('Preview session error')
  finally:
   if track:await track.close()
   if pc:await pc.close()
   if self.owner is ws:self.owner=None
   self.sockets.discard(ws);await ws.close()
  return ws
 async def health(self,request):
  return web.json_response({'service':'a7z-imx219-preview','device':os.path.exists('/dev/video0'),
    'viewer':self.owner is not None,'width':WIDTH,'height':HEIGHT,'fps':FPS})
 async def shutdown(self,app):
  for ws in list(self.sockets):await ws.close(code=1001,message=b'Service stopping')

def main():
 logging.basicConfig(level=logging.INFO)
 preview=Preview();app=web.Application();app.router.add_get('/',preview.handle)
 app.router.add_get('/health',preview.health);app.on_shutdown.append(preview.shutdown)
 web.run_app(app,host='0.0.0.0',port=8443,access_log=None)
if __name__=='__main__':main()
