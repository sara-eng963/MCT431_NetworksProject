"""Carry operator commands and live status over MQTT, using the same rules as HTTP.

The broker decides who may publish. This bridge decides whether a command is valid.
"""
import collections
import json
import queue
import threading
import time

import paho.mqtt.client as mqtt
from pydantic import ValidationError
from mqtt_topics import COMMAND,IDENTIFIER,ONLINE,REJECTED,REPLY,SERVICE,STATUS
from operator_commands import CommandRequest,IdentifierRequest

MAX_PAYLOAD=1024
STATUS_FIELDS=('mode','state','connected','configured','fault','batch_waits','batch_id','config','produced','inspected',
               'accepted','rejected','waiting','inflight','outcome','link','asleep')

def explain(error):
    """One short line per problem, without echoing the submitted values."""
    return '; '.join('.'.join(map(str,item['loc']))+': '+item['msg'] if item['loc'] else item['msg']
                     for item in error.errors(include_url=False,include_input=False))[:300]

class MqttBridge:
    def __init__(self,system,host,port,password,heartbeat=1.0):
        self.system=system;self.heartbeat=heartbeat;self.running=True
        self.tasks=queue.Queue(maxsize=50);self.nonces=collections.OrderedDict()
        self.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=SERVICE,
                                protocol=mqtt.MQTTv311,clean_session=True)
        self.client.username_pw_set(SERVICE,password)
        self.client.will_set(ONLINE,'offline',qos=1,retain=True)
        self.client.reconnect_delay_set(1,10)
        self.client.on_connect=self.on_connect;self.client.on_subscribe=self.on_subscribe
        self.client.on_disconnect=self.on_disconnect;self.client.on_message=self.on_message
        self.ready=threading.Event()
        # connect_async keeps the web page working when the broker is not running yet.
        self.client.connect_async(host,port,keepalive=10);self.client.loop_start()
        self.threads=[threading.Thread(target=target,daemon=True) for target in (self.work,self.report)]
        for thread in self.threads:thread.start()

    def on_connect(self,client,userdata,flags,reason,properties):
        if reason.is_failure:
            self.system.event('mqtt_connection_failed',reason=str(reason));return
        client.subscribe([(topic,1) for topic in (IDENTIFIER,COMMAND,REJECTED)])

    def on_subscribe(self,client,userdata,mid,codes,properties):
        if any(code.is_failure for code in codes):
            self.system.event('mqtt_connection_failed',reason='Broker refused a command subscription');return
        client.publish(ONLINE,'online',qos=1,retain=True)
        self.system.event('mqtt_connected');self.ready.set()

    def on_disconnect(self,client,userdata,flags,reason,properties):
        self.ready.clear()
        if self.running:self.system.event('mqtt_disconnected',reason=str(reason))

    def reply(self,phase,**values):
        self.client.publish(REPLY,json.dumps({'phase':phase,'time_ms':time.time_ns()//1_000_000,**values}),qos=1)

    def reject(self,reason,cmd_id=None,**values):
        self.system.event('command_rejected',source='mqtt',cmd_id=cmd_id,reason=reason,**values)
        self.reply('rejected',cmd_id=cmd_id,reason=reason,**values)

    def on_message(self,client,userdata,message):
        try:
            if message.topic==REJECTED:self.on_broker_rejection(message.payload);return
            # A stored command would otherwise run again whenever the gateway reconnects.
            if message.retain:self.reject('Retained commands are not accepted');return
            if len(message.payload)>MAX_PAYLOAD:self.reject(f'Payload exceeds {MAX_PAYLOAD} bytes');return
            model=IdentifierRequest if message.topic==IDENTIFIER else CommandRequest
            try:request=model.model_validate_json(message.payload)
            except ValidationError as error:self.reject('Malformed: '+explain(error));return
            if model is CommandRequest:
                self.system.event('command_received',source='mqtt',cmd_id=request.cmd_id,action=request.action)
                self.reply('delivery',cmd_id=request.cmd_id,action=request.action)
            try:self.tasks.put_nowait(request)
            except queue.Full:self.reject('Gateway is busy; try again',cmd_id=getattr(request,'cmd_id',None))
        except Exception as error:
            # One bad message must not stop the network thread.
            self.system.event('mqtt_error',reason=str(error))

    def on_broker_rejection(self,payload):
        item=json.loads(payload)
        details={key:item.get(key) for key in ('username','client_id','address','topic')}
        self.system.event('access_rejected',source='mqtt-broker',reason=item['reason'],**details)
        if item['kind']=='publish':
            self.reply('rejected',cmd_id=None,reason=item['reason'],client_id=item.get('client_id'))

    def work(self):
        while self.running:
            try:request=self.tasks.get(timeout=.1)
            except queue.Empty:continue
            if isinstance(request,IdentifierRequest):self.issue(request.nonce)
            else:self.execute(request)

    def issue(self,nonce):
        # QoS 1 may deliver the request twice; the same nonce gets the same identifier.
        if nonce not in self.nonces:
            try:self.nonces[nonce]=self.system.reserve_identifier()
            except (ValueError,RuntimeError) as error:self.reject(str(error),nonce=nonce);return
            while len(self.nonces)>100:self.nonces.popitem(last=False)
        self.reply('identifier',nonce=nonce,cmd_id=self.nonces[nonce],expires_in_seconds=5)

    def execute(self,request):
        identifier=request.cmd_id;accepted=[]
        def accept():
            accepted.append(True);self.reply('acceptance',cmd_id=identifier,action=request.action)
        try:result=self.system.command(request.action,request.values,identifier,source='mqtt',on_accept=accept)
        except Exception as error:
            if not accepted:
                self.system.release_identifier(identifier)
                self.reject(str(error),cmd_id=identifier,action=request.action)
            else:self.reply('completion',cmd_id=identifier,action=request.action,result='failed',
                            reason=str(error),state=self.system.snapshot()['state'])
            return
        if not accepted:self.system.event('duplicate_suppressed',source='mqtt',cmd_id=identifier,action=request.action)
        self.reply('completion',cmd_id=identifier,action=request.action,result='success',
                   state=result['state'],duplicate=not accepted)

    def report(self):
        previous=None;sent=0;sequence=0
        while self.running:
            time.sleep(.1)
            if not self.ready.is_set():previous=None;continue
            snapshot=self.system.snapshot();status={key:snapshot[key] for key in STATUS_FIELDS}
            now=time.monotonic()
            if status!=previous or now-sent>=self.heartbeat:
                previous=status;sent=now;sequence+=1
                self.client.publish(STATUS,json.dumps({**status,'sequence':sequence,
                    'time_ms':time.time_ns()//1_000_000}),qos=0,retain=True)

    def close(self):
        self.running=False
        for thread in self.threads:thread.join(timeout=2)
        if self.ready.is_set():
            try:self.client.publish(ONLINE,'offline',qos=1,retain=True).wait_for_publish(timeout=2)
            except (ValueError,RuntimeError):pass
        self.client.disconnect();self.client.loop_stop()
