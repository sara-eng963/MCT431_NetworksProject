"""Gateway HTTP commands, sign-in, WebSocket status, mode selection and optional MQTT operator access."""
import argparse
import asyncio
import json
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI,HTTPException,Request,WebSocket,WebSocketDisconnect
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse,JSONResponse,Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,ConfigDict,Field,StrictBool,StrictInt
import uvicorn
from benchmark_mode import BenchmarkMode,BenchmarkRequest,ModeRequest
from firmware import SLOT_SIZE
from mqtt_topics import PROFILE,SERVICE
from operator_commands import CommandRequest
from operator_login import ACCOUNT,COOKIE,SESSION_S,OperatorLogin,SignInRefused
from system import ProductionSystem

ROOT=Path(__file__).resolve().parents[1]
SETUP=ROOT/'.tools/inspection-network.json'
STATIC=ROOT/'Gateway/static'
SOUNDS=STATIC/'sounds'

class ConnectRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    serial_port:str=Field(min_length=1,max_length=32)
    host:str=Field(default='',max_length=253)
    port:StrictInt=Field(default=9000,ge=1,le=65535)
    link:Literal['tcp','relay']='tcp'

class SignInRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    username:str=Field(max_length=100)
    password:str=Field(max_length=200)

class PowerRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    idle_s:StrictInt=Field(ge=0,le=3600)
    sensor_failed:StrictBool

def create_app(system=None,folder=None,mqtt=None,benchmark=None,setup_file=None,login=None):
    owns_system=system is None
    if system is None:system=ProductionSystem(folder or ROOT/'logs'/f'milestone1-{time.time_ns()}')
    benchmark=benchmark or BenchmarkMode(system)
    def snapshot():return {**system.snapshot(),'benchmark':benchmark.snapshot()}
    def refuse(action,error):
        system.event('command_rejected',source='http',cmd_id=None,action=action,reason=str(error))
        raise HTTPException(status_code=409,detail=str(error)) from error
    @asynccontextmanager
    async def lifespan(app):
        bridge=None
        if mqtt:
            from mqtt_bridge import MqttBridge
            bridge=MqttBridge(system,mqtt['host'],mqtt['port'],mqtt['password'])
        yield
        await asyncio.to_thread(benchmark.close)
        if bridge:await asyncio.to_thread(bridge.close)
        if owns_system:await asyncio.to_thread(system.close)
    app=FastAPI(title='MCT431 production gateway',lifespan=lifespan)
    app.state.system=system

    @app.exception_handler(RequestValidationError)
    async def malformed(request:Request,error:RequestValidationError):
        fields='; '.join('.'.join(map(str,item['loc'][1:]))+': '+item['msg'] for item in error.errors())
        system.event('command_rejected',source='http',cmd_id=None,reason='Malformed: '+fields[:300])
        return await request_validation_exception_handler(request,error)

    @app.middleware('http')
    async def only_signed_in(request:Request,call_next):
        path=request.url.path
        if login and path.startswith('/api/') and path!='/api/session' and not login.allows(request):
            return JSONResponse({'detail':'Sign in first'},status_code=401)
        return await call_next(request)

    @app.get('/')
    def index():return FileResponse(STATIC/'dashboard/index.html')

    @app.get('/classic')
    def classic():return FileResponse(STATIC/'index.html')

    app.mount('/assets',StaticFiles(directory=STATIC/'dashboard/assets',check_dir=False))
    app.mount('/sounds',StaticFiles(directory=SOUNDS,check_dir=False))

    @app.get('/api/session')
    def session(request:Request):
        signed_in=login is None or login.allows(request)
        return {'signed_in':signed_in,'username':login.username if login and signed_in else None,
                'sounds':sorted(item.name for item in SOUNDS.glob('*.*')) if signed_in and SOUNDS.is_dir() else []}

    @app.post('/api/session')
    def sign_in(body:SignInRequest,request:Request,response:Response):
        if login:
            try:token=login.sign_in(body.username,body.password)
            except SignInRefused as exc:
                system.event('sign_in_refused',source='http',address=request.client.host,reason=str(exc))
                raise HTTPException(status_code=401,detail=str(exc)) from exc
            response.set_cookie(COOKIE,token,max_age=SESSION_S,httponly=True,samesite='strict')
            system.event('signed_in',source='http',address=request.client.host)
        return {'signed_in':True}

    @app.delete('/api/session')
    def sign_out(request:Request,response:Response):
        if login:login.sign_out(request)
        response.delete_cookie(COOKIE)
        return {'signed_in':False}

    @app.get('/api/status')
    def status():return snapshot()

    @app.post('/api/mode')
    def mode(body:ModeRequest):
        try:benchmark.switch(body.mode)
        except ValueError as exc:refuse('mode',exc)
        return snapshot()

    @app.post('/api/benchmark/start')
    def benchmark_start(body:BenchmarkRequest):
        try:benchmark.start(body)
        except ValueError as exc:refuse('benchmark',exc)
        return benchmark.snapshot()

    @app.post('/api/benchmark/stop')
    def benchmark_stop():
        try:benchmark.stop()
        except ValueError as exc:refuse('benchmark',exc)
        return benchmark.snapshot()

    @app.post('/api/command-id')
    def command_id():
        try:return {'cmd_id':system.reserve_identifier(),'expires_in_seconds':5}
        except ValueError as exc:raise HTTPException(status_code=409,detail=str(exc)) from exc

    @app.get('/api/setup')
    def setup():
        saved=json.loads(setup_file.read_text()) if setup_file and setup_file.exists() else {}
        return {'serial_port':'COM7',**saved}

    @app.post('/api/connect')
    def connect(body:ConnectRequest):
        try:
            if body.link=='tcp' and not body.host:raise ValueError('Enter the IP address of ESP32 B')
            result=system.connect(body.serial_port,body.host,body.port,body.link)
        except (ValueError,RuntimeError,TimeoutError,ConnectionError,OSError) as exc:
            raise HTTPException(status_code=409,detail=str(exc)) from exc
        # Both stations answered, so offer these addresses the next time the page opens.
        if setup_file:
            saved=body.model_dump()
            # The internet link needs no address. Keep the last one for the next direct connection.
            if not saved['host'] and setup_file.exists():saved['host']=json.loads(setup_file.read_text()).get('host','')
            setup_file.write_text(json.dumps(saved),encoding='utf-8')
        return result

    @app.post('/api/power')
    def power(body:PowerRequest):
        try:system.set_power(body.idle_s,body.sensor_failed)
        except ValueError as exc:refuse('power',exc)
        return snapshot()

    @app.post('/api/firmware')
    async def update(request:Request):
        # New firmware replaces everything on B, so an operator on another PC may not send it.
        if request.client.host not in ('127.0.0.1','::1'):
            system.event('command_rejected',source='http',cmd_id=None,action='firmware',reason='Not sent from the gateway PC')
            raise HTTPException(status_code=403,detail='Update the firmware from the gateway PC')
        if request.headers.get('content-type')!='application/octet-stream':
            raise HTTPException(status_code=415,detail='Send the firmware file as application/octet-stream')
        image=bytearray()
        async for part in request.stream():
            image+=part
            if len(image)>SLOT_SIZE:refuse('firmware',ValueError('This firmware is too large for ESP32 B'))
        try:await asyncio.to_thread(system.update_firmware,bytes(image))
        except ValueError as exc:refuse('firmware',exc)
        return snapshot()

    @app.post('/api/command')
    def command(body:CommandRequest):
        accepted=[]
        try:return system.command(body.action,body.values,body.cmd_id,source='http',on_accept=lambda:accepted.append(True))
        except (ValueError,RuntimeError,TimeoutError,ConnectionError,OSError) as exc:
            system.release_identifier(body.cmd_id)
            if not accepted:system.event('command_rejected',source='http',cmd_id=body.cmd_id,action=body.action[:32],reason=str(exc))
            raise HTTPException(status_code=409,detail=str(exc)) from exc

    @app.websocket('/ws/status')
    async def websocket(ws:WebSocket):
        await ws.accept()
        try:
            while True:
                if login and not login.allows(ws):await ws.close(4401,'Sign in first');return
                await ws.send_json(snapshot())
                await asyncio.sleep(.2)
        except (WebSocketDisconnect,RuntimeError):pass
    return app

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bind',default='127.0.0.1',help='Use 0.0.0.0 for a separate LAN operator PC')
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--log-dir')
    parser.add_argument('--mqtt',action='store_true',help='Also accept operator commands from the MQTT broker')
    args=parser.parse_args()
    if not ACCOUNT.is_file():parser.error('Run scripts/setup_login.py once to create the operator account.')
    login=OperatorLogin(json.loads(ACCOUNT.read_text(encoding='utf-8')))
    mqtt=None
    if args.mqtt:
        if not PROFILE.is_file():parser.error('Start scripts/mqtt_broker.py once to create the MQTT accounts.')
        profile=json.loads(PROFILE.read_text(encoding='utf-8'))
        if SERVICE not in profile['accounts']:parser.error('Restart scripts/mqtt_broker.py to add the operator accounts.')
        mqtt=dict(host=profile['host'],port=profile['port'],password=profile['accounts'][SERVICE])
    uvicorn.run(create_app(folder=args.log_dir,mqtt=mqtt,setup_file=SETUP,login=login),host=args.bind,port=args.port)

if __name__=='__main__':main()
