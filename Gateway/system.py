"""Milestone 1 coordination. The only verdict source is inspection station B."""
import collections
import concurrent.futures
import csv
import hashlib
import json
import queue
import threading
import time
from pathlib import Path

import serial
from production_cli import Gateway
from inspection_client import Asleep,InspectionClient
from relay_link import NotSetUp
import firmware

UPDATE_WAIT=200      # B gives new firmware 120 s to work, then restarts into the previous one.
UPDATE_TRIES=3
RETRY_S=1            # Pause between two attempts to reach a lost B.
WAKE_WAIT=75         # B sleeps for 30 s and joins its network in a few seconds. This covers one failed try.


class SourceLink:
    def __init__(self, port, folder, on_part):
        self.uart=serial.Serial(port=None,baudrate=115200,timeout=.05,write_timeout=1)
        self.uart.dtr=False;self.uart.rts=False;self.uart.port=port;self.uart.open()
        self.gateway=Gateway(self.uart,folder/f'serial-{time.time_ns()}.jsonl',on_part=on_part)
        self.thread=threading.Thread(target=self.gateway.pump,daemon=True)
        self.thread.start()
        deadline=time.monotonic()+4
        while self.gateway.boot is None and not self.gateway.failure and time.monotonic()<deadline:
            time.sleep(.01)
        if self.gateway.boot is None:
            self.close();raise ConnectionError('Production station did not return a valid status')

    @property
    def last_id(self):return self.gateway.last_cmd
    @property
    def batch(self):return self.gateway.batch
    @property
    def failure(self):return self.gateway.failure
    def command(self,*args,**kwargs):return self.gateway.command(*args,**kwargs)
    def close(self):
        self.gateway.running=False;self.thread.join(timeout=2)
        self.uart.close();self.gateway.log_file.close()


class InspectorLink:
    """Only this worker owns B's socket, including cancellation/reset ordering."""
    def __init__(self, host, port, folder, allocate, connection=None, name='tcp'):
        self.encrypted=connection is not None
        self.client=InspectionClient(host,port,folder/f'{name}-{time.time_ns()}.jsonl',connection)
        self.allocate=allocate
        self.tasks=queue.Queue()
        self.cancel=threading.Event()
        self.running=True;self.failure=None
        self.thread=threading.Thread(target=self.work,daemon=True);self.thread.start()

    @property
    def last_id(self):return self.client.last_id
    @property
    def settings(self):return self.client.settings
    @settings.setter
    def settings(self,values):self.client.settings=values
    def submit(self,op,*args,identifier=None):
        future=concurrent.futures.Future()
        self.tasks.put((future,op,args,identifier));return future
    def work(self):
        try:
            while self.running:
                try:future,op,args,identifier=self.tasks.get(timeout=.02)
                except queue.Empty:
                    self.client.poll();continue
                if future.cancelled():continue
                try:
                    if op=='run':
                        # args: a function that uses the open client, and its other arguments.
                        future.set_result(args[0](self.client,*args[1:]));continue
                    if identifier is None:identifier=self.allocate()
                    if op=='inspect':
                        # Clear cancellation only when the dispatcher explicitly re-enables it.
                        result=self.client.inspect(*args,identifier=identifier,cancel=self.cancel)
                    else:result=getattr(self.client,op)(*args,identifier=identifier)
                    future.set_result(result)
                except (InterruptedError,firmware.UpdateRefused) as exc:future.set_exception(exc)
                except Exception as exc:
                    future.set_exception(exc);raise
        except Exception as exc:
            self.failure=exc
            while True:
                try:future,*_=self.tasks.get_nowait();future.set_exception(exc)
                except queue.Empty:break
        finally:self.running=False;self.client.close()
    def close(self):
        self.cancel.set();self.running=False;self.thread.join(timeout=2)


def open_tcp(host,port,folder,allocate):
    """Direct TCP, encrypted when this gateway has B's key."""
    from relay_link import SecureTcp,saved_key
    key=saved_key()
    return InspectorLink(host,port,folder,allocate,key and SecureTcp(host,port,key))


def open_relay(folder,allocate):
    """Reach B through the internet broker when it is on another network."""
    from relay_link import RelayConnection
    return InspectorLink(None,None,folder,allocate,RelayConnection(),'relay')


class ProductionSystem:
    def __init__(self, folder, source_factory=SourceLink, inspector_factory=open_tcp, relay_factory=open_relay):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.operation=threading.Lock()
        self.events=collections.deque(maxlen=200)
        self.event_file=(self.folder/'events.jsonl').open('a',encoding='utf-8',buffering=1)
        self.source_factory=source_factory;self.inspector_factory=inspector_factory;self.relay_factory=relay_factory
        self.source=None;self.inspector=None;self.serial_port=None;self.host=None;self.port=9000;self.link='tcp'
        self.state='Idle';self.fault=None;self.connected=False;self.configured=False
        self.mode='production'
        self.config={};self.batch=0;self.identifier=0;self.epoch=0
        self.waiting=collections.deque();self.inflight=None;self.records={}
        self.received=0;self.accepted=0;self.rejected=0;self.production_finished=False
        self.outcome='No batch';self.command_cache={};self.active_command=None
        self.reservation=None
        self.firmware=None;self.update=None
        # What the operator chose for B. It is sent again after every start of B.
        self.power={'idle_s':300,'sensor_failed':False}
        self.asleep=None          # why B sleeps, when it said so
        self.waking=False         # an operator action waits for B
        self.returning=False      # B failed; the gateway keeps trying to reach it
        self.interrupted=False    # the fault stopped a batch, so only the operator may clear it
        self.held=None            # 'Running' or 'Paused': the state to return to when B is back
        self.source_held=False    # the gateway paused A because of that
        self.lost=threading.Event()
        self.running=True
        self.dispatcher=threading.Thread(target=self.dispatch,daemon=True);self.dispatcher.start()
        self.recovery=threading.Thread(target=self.recover,daemon=True);self.recovery.start()

    def event(self,kind,**values):
        with self.lock:
            item={'event':kind,'time_ns':time.time_ns(),'monotonic_ns':time.monotonic_ns(),**values}
            self.events.append(item);self.event_file.write(json.dumps(item)+'\n')

    def allocate(self):
        with self.lock:
            self.identifier=max(self.identifier,self.source.last_id if self.source else 0,
                                self.inspector.last_id if self.inspector else 0)+1
            if self.identifier>0xffffffff:raise RuntimeError('Identifier space exhausted; restart devices')
            return self.identifier

    def reserve_identifier(self):
        with self.lock:
            if self.reservation and time.monotonic()<self.reservation[1]:
                raise ValueError('Another operator command is being prepared')
            identifier=self.allocate();self.reservation=(identifier,time.monotonic()+5)
            return identifier

    def release_identifier(self,identifier):
        with self.lock:
            if self.reservation and self.reservation[0]==identifier:self.reservation=None

    def open_inspector(self):
        if self.link=='relay':inspector=self.relay_factory(self.folder,self.allocate)
        else:inspector=self.inspector_factory(self.host,self.port,self.folder,self.allocate)
        inspector.settings=self.sleep_settings()
        try:self.firmware=inspector.submit('run',firmware.read_info).result(timeout=5)
        except Exception:
            inspector.close();raise
        self.asleep=None
        return inspector

    def reach(self,open_link,key_works=False):
        """Open a link to B. If B sleeps or still waits for the previous link, keep trying."""
        deadline=time.monotonic()+WAKE_WAIT;setup_problem=False
        try:
            while True:
                try:return open_link()
                except OSError as exc:
                    if isinstance(exc,Asleep) and exc.reason=='sensor':raise
                    # B may fall asleep during the handshake, which looks like a wrong key once.
                    if isinstance(exc,NotSetUp) and setup_problem and not key_works:raise
                    setup_problem=isinstance(exc,NotSetUp)
                    if not self.running or time.monotonic()>=deadline:raise
                self.waking=True;time.sleep(.5)
        finally:self.waking=False

    def wake_for_test(self,host):
        """Before a benchmark: a short contact wakes B and restarts its idle time."""
        began=time.monotonic()
        link=self.reach(lambda:self.inspector_factory(host,9000,self.folder,self.allocate))
        # After a sleep, B's MQTT client needs up to 5 s to reach the broker.
        if time.monotonic()-began>2:time.sleep(5)
        link.close()

    def sleep_settings(self):
        return self.power['idle_s'],self.power['sensor_failed'],bool(self.held or self.state in ('Running','Paused'))

    def set_power(self,idle_s,sensor_failed):
        if idle_s and not 20<=idle_s<=3600:raise ValueError('The idle time must be 0 (never) or 20 to 3600 s')
        with self.lock:
            if self.power=={'idle_s':idle_s,'sensor_failed':sensor_failed}:return
            self.power={'idle_s':idle_s,'sensor_failed':sensor_failed}
        self.event('sleep_settings',idle_s=idle_s,sensor_failed=sensor_failed)

    def check_links(self):
        """Turn a lost link into a fault, unless B only sleeps because nothing happened."""
        if self.inspector:self.inspector.settings=self.sleep_settings()
        if not self.connected or self.active_command is not None or self.updating:return
        lost=self.inspector.failure
        if isinstance(lost,Asleep) and not self.asleep:
            self.asleep={'reason':lost.reason,'message':str(lost)}
            self.event('inspector_asleep',reason=str(lost))
        idle=bool(lost and self.asleep and self.asleep['reason']=='idle')
        if idle and self.state=='Idle' and not self.source.failure:
            self.connected=False;self.configured=False
            return
        failure=self.source.failure or lost
        if not failure:return
        if self.held:
            if self.source.failure:self.set_fault(str(failure))     # Without A the batch cannot go on.
        elif isinstance(lost,OSError) and not self.source.failure and self.state in ('Running','Paused'):
            self.hold(str(lost))
        else:self.set_fault(str(failure))
        self.returning=bool(lost and not idle)
        if self.returning:self.lost.set()

    def hold(self,reason):
        """B is lost in the middle of a batch. Keep the batch, so it can go on when B is back."""
        self.held=self.state;self.source_held=False
        self.interrupted=True;self.state='Fault';self.fault=reason;self.outcome='Fault — batch waits for B'
        self.epoch+=1
        self.event('fault',reason=reason,batch_id=self.batch,batch_waits=True)

    def pause_source(self):
        """Stop making parts while B is away. A keeps its heartbeats, because it cannot resume from a fault."""
        with self.lock:
            if self.held!='Running' or self.source_held or self.production_finished:return
            identifier=self.allocate()
        try:self.source.command('pause',cmd_id=identifier);self.source_held=True
        except Exception as exc:
            # A refuses the pause if it made its last part at the same moment.
            end=time.monotonic()+2
            while not self.production_finished and time.monotonic()<end:time.sleep(.02)
            if not self.production_finished:self.set_fault(str(exc))

    def continue_batch(self):
        """B is back and has forgotten everything. Give it the rule again and go on with the same part."""
        with self.lock:
            # An operator command that is on its way goes first. It already has a lower identifier.
            if self.reservation or not self.held or self.inspector.failure or self.power['sensor_failed']:return
            first,second,third=self.allocate(),self.allocate(),self.allocate()
        try:
            self.inspector.submit('reset',identifier=first).result(timeout=5)
            self.inspector.submit('configure',self.batch,self.config['inspection_ms'],self.config['n'],self.config['k'],
                                  identifier=second).result(timeout=5)
        except OSError:return     # B is lost again, so the batch still waits.
        except Exception as exc:self.set_fault(str(exc));return
        try:
            if self.source_held:self.source.command('resume',cmd_id=third)
        except Exception as exc:self.set_fault(str(exc));return
        with self.lock:
            if not self.held:return
            self.state,self.held=self.held,None
            self.source_held=self.interrupted=False;self.fault=None;self.outcome='In progress';self.epoch+=1
            self.event('batch_continued',batch_id=self.batch,inspected=self.accepted+self.rejected,
                       target=self.config['target'],state=self.state)
            # The verdict of this part never arrived, so it is inspected again and counted once.
            if self.inflight is not None:self.send_job(self.inflight)

    def recover(self):
        """Reach B again after a fault, then continue its batch. Without a batch, clear the fault."""
        while self.running:
            self.lost.wait(RETRY_S);self.lost.clear()
            if self.reservation or not (self.returning or self.held):continue
            clear=False
            with self.operation:
                self.pause_source()
                if self.returning:
                    try:link=self.open_inspector()
                    except Exception:continue
                    self.inspector.close()
                    with self.lock:self.inspector=link;self.returning=False;clear=not self.interrupted
                    self.event('inspector_back')
                self.continue_batch()
            if clear:
                try:self.command('stop',source='recovery')
                except Exception:pass     # The fault stays, and the page shows it.

    @property
    def updating(self):return bool(self.update and self.update['state'] in ('sending','restarting'))

    def update_firmware(self,image):
        """Start sending new firmware to B. Progress and the outcome are in the status."""
        version=firmware.check_image(image)
        with self.operation,self.lock:
            if self.updating:raise ValueError('An update is already running')
            if self.mode!='production':raise ValueError('Switch to Production mode first')
            if not self.connected:raise ValueError('Connect both stations first')
            if self.state!='Idle':raise ValueError('Update only while Idle')
            if not getattr(self.inspector,'encrypted',False):
                raise ValueError('Updates need the encrypted link. Run scripts/setup_relay.py first')
            if not self.firmware:raise ValueError('Install the first firmware with updates by USB')
            self.configured=False
            before=dict(self.firmware)
            self.update={'state':'sending','version':version,'from_version':before['version'],
                         'sent':0,'size':len(image),'message':None}
        self.event('firmware_update_started',version=version,from_version=before['version'],
                   size=len(image),sha256=hashlib.sha256(image).hexdigest())
        threading.Thread(target=self.run_update,args=(image,before),daemon=True).start()

    def run_update(self,image,before):
        def progress(sent):self.update['sent']=min(sent,len(image))
        def end(state,message):
            self.event('firmware_update_'+state,version=self.update['version'],reason=message,
                       running=(self.firmware or {}).get('version'))
            self.update.update(state=state,message=message)
        for left in reversed(range(UPDATE_TRIES)):
            try:self.inspector.submit('run',firmware.send_image,image,progress).result();break
            except Exception as exc:
                # A refusal leaves the link open. After the last try, a lost link is a normal station fault.
                if isinstance(exc,firmware.UpdateRefused) or not left:end('failed',str(exc));return
                self.event('firmware_update_retry',version=self.update['version'],reason=str(exc))
                with self.lock:self.connected=False
                self.inspector.close()
                try:self.inspector=self.reach(self.open_inspector,key_works=True)
                except Exception as lost:end('failed',str(lost));self.set_fault(str(lost));self.returning=True;return
                with self.lock:self.connected=True
                # Only B's last answer was lost, and it already restarted into the new firmware.
                if self.firmware and self.firmware['slot']!=before['slot']:break
                self.update['sent']=0
        with self.lock:self.connected=False;self.update['state']='restarting'
        self.inspector.close()
        self.event('firmware_update_restarting',version=self.update['version'])
        deadline=time.monotonic()+UPDATE_WAIT;reason='no answer'
        while self.running and time.monotonic()<deadline:
            time.sleep(1)
            try:
                self.inspector=self.open_inspector()
                self.inspector.submit('reset').result(timeout=5)
            except Exception as exc:
                self.inspector.close();reason=str(exc);continue
            with self.lock:self.connected=True
            if self.firmware and self.firmware['slot']!=before['slot']:end('completed','ESP32 B runs the new firmware')
            else:end('returned','The new firmware did not work, so ESP32 B went back to the previous one')
            return
        end('failed','ESP32 B did not come back: '+reason)
        self.set_fault('ESP32 B did not come back after the update')

    def connect(self,serial_port,host,port=9000,link='tcp'):
        with self.operation:
            with self.lock:
                if self.updating:raise ValueError('Wait until the firmware update has finished')
                if self.mode!='production':raise ValueError('Switch to Production mode first')
                if self.state in ('Running','Paused'):raise ValueError('Stop the batch before reconnecting')
            self.disconnect()
            self.serial_port=serial_port;self.host=host;self.port=port;self.link=link
            # An earlier fault must not hide why this attempt fails.
            with self.lock:self.state='Idle';self.fault=None
            try:
                self.source=self.source_factory(serial_port,self.folder,self.receive_part)
                self.inspector=self.reach(self.open_inspector)
                identifier=self.allocate()
                if self.source.batch:self.source.command('stop',cmd_id=identifier)
                self.inspector.submit('reset',identifier=identifier).result(timeout=5)
                with self.lock:
                    self.connected=True;self.state='Idle';self.fault=None
                    self.configured=False;self.outcome='Ready to configure'
                self.event('connected',serial_port=serial_port,host=host,port=port,link=link)
            except Exception as exc:
                self.disconnect();self.set_fault(str(exc));raise
            return self.snapshot()

    def change_mode(self,mode):
        """Release both stations, so production and benchmark traffic cannot mix."""
        with self.lock:
            if self.updating:raise ValueError('Wait until the firmware update has finished')
            if self.state in ('Running','Paused'):raise ValueError('Stop the batch before changing mode')
            if self.state=='Fault' and self.connected:raise ValueError('Press Stop to clear the fault before changing mode')
        self.disconnect()
        with self.lock:self.mode=mode
        self.event('mode_changed',mode=mode)

    def disconnect(self):
        with self.lock:
            self.connected=False;self.configured=False;self.epoch+=1
            self.asleep=None;self.returning=False;self.interrupted=False;self.held=None
        if self.source:self.source.close();self.source=None
        if self.inspector:self.inspector.close();self.inspector=None

    def set_fault(self,reason):
        with self.lock:
            if self.state=='Fault' and not self.held:return
            self.interrupted=bool(self.held or self.state in ('Running','Paused'));self.held=None
            self.state='Fault';self.fault=reason;self.outcome='Fault — batch incomplete'
            self.configured=False;self.epoch+=1
            if self.inspector:self.inspector.cancel.set()
            # Withhold heartbeats: A must stop safely even if its command channel failed.
            if self.source:self.source.gateway.running=False
            self.event('fault',reason=reason,batch_id=self.batch)

    @staticmethod
    def validate_config(values):
        names={'target','cycle_ms','inspection_ms','n','k','capacity'}
        if set(values)!=names:raise ValueError('Supply target, cycle_ms, inspection_ms, n, k and capacity')
        if any(type(v) is not int for v in values.values()):raise ValueError('Configuration values must be integers')
        for key in ('target','n'):
            if not 1<=values[key]<=0xffffffff:raise ValueError(f'{key} must be a positive 32-bit integer')
        if not 0<=values['k']<=0xffffffff:raise ValueError('k must be an unsigned 32-bit integer')
        for key in ('cycle_ms','inspection_ms'):
            if not 10<=values[key]<=3600000:raise ValueError(f'{key} must be 10..3600000 ms')
        if not 1<=values['capacity']<=10000:raise ValueError('Queue capacity must be 1..10000')

    def command(self,action,values=None,cmd_id=None,source='local',on_accept=None):
        """Run one command. on_accept is called after validation, before any device acts."""
        values={} if values is None else values
        with self.lock:
            # The command may have to wait while the gateway reconnects to B. It keeps its identifier.
            if self.reservation and self.reservation[0]==cmd_id and time.monotonic()<self.reservation[1]:
                self.reservation=(cmd_id,time.monotonic()+120)
        with self.operation:
            with self.lock:
                request={'action':action,'values':values}
                if cmd_id is not None and cmd_id in self.command_cache:
                    old,result=self.command_cache[cmd_id]
                    if old!=request:raise ValueError('Identifier reused for a different command')
                    return result
                if action not in ('configure','start','pause','resume','stop'):raise ValueError('Unknown command')
                if self.updating:raise ValueError('Wait until the firmware update has finished')
                if self.mode!='production':raise ValueError('Switch to Production mode first')
                retry=action=='stop' and self.state=='Fault' and self.source and self.inspector
                # New settings wake B. It forgot the old ones, so no other command makes sense.
                wake=action=='configure' and self.asleep and self.state=='Idle' and not self.connected
                if not self.connected and not retry and not wake:raise ValueError('Connect both stations first')
                if action=='configure':
                    self.validate_config(values)
                    if self.state=='Fault':raise ValueError(f'Station fault: {self.fault}. Send Stop to clear it, then Configure')
                    if self.state!='Idle':raise ValueError('Configure only while Idle')
                elif values:raise ValueError('Only Configure accepts settings')
                elif action=='start' and (self.state!='Idle' or not self.configured):raise ValueError('Configure before Start')
                elif action=='pause' and self.state!='Running':raise ValueError('Pause requires Running')
                elif action=='resume' and self.state!='Paused':raise ValueError('Resume requires Paused')
            if cmd_id is None:cmd_id=self.allocate()
            else:
                with self.lock:
                    reserved=self.reservation and self.reservation[0]==cmd_id and time.monotonic()<self.reservation[1]
                    if not reserved and (type(cmd_id) is not int or not max(self.identifier,self.source.last_id,self.inspector.last_id)<cmd_id<=0xffffffff):
                        raise ValueError('New command ID must exceed all previously used identifiers')
                    self.identifier=max(self.identifier,cmd_id)
                    self.active_command=cmd_id
                    self.release_identifier(cmd_id)
            self.active_command=cmd_id
            self.event('command_delivery',cmd_id=cmd_id,action=action,source=source)
            self.event('command_acceptance',cmd_id=cmd_id,action=action,source=source)
            try:
                if on_accept:on_accept()
                # Stop may reopen failed links to perform an abort. A comes first, so production ends even
                # when B cannot be reached.
                if action=='stop':
                    with self.lock:
                        self.epoch+=1;self.state='Paused';self.inspector.cancel.set();self.connected=False;self.held=None
                    if self.source.failure or not self.source.gateway.running:
                        self.source.close();self.source=self.source_factory(self.serial_port,self.folder,self.receive_part)
                if wake:
                    self.inspector.close();self.inspector=self.reach(self.open_inspector)
                    # B restarted, so any identifier below this command's is new to it.
                    self.inspector.submit('reset',identifier=cmd_id-1).result(timeout=5)
                    with self.lock:self.connected=True
                if action=='configure':
                    self.source.command('configure',values['target'],values['cycle_ms'],cmd_id=cmd_id)
                    batch=self.source.batch
                    self.inspector.submit('configure',batch,values['inspection_ms'],values['n'],values['k'],identifier=cmd_id).result(timeout=5)
                    with self.lock:
                        self.epoch+=1;self.config=dict(values);self.batch=batch
                        self.waiting.clear();self.inflight=None;self.records={}
                        self.received=self.accepted=self.rejected=0;self.production_finished=False
                        self.configured=True;self.outcome='Configured';self.fault=None
                elif action=='start':
                    with self.lock:
                        self.state='Running';self.configured=False;self.outcome='In progress'
                        self.inspector.cancel.clear()
                    self.source.command('start',cmd_id=cmd_id)
                elif action=='pause':
                    with self.lock:self.state='Paused'
                    if not self.production_finished:self.source.command('pause',cmd_id=cmd_id)
                elif action=='resume':
                    if not self.production_finished:self.source.command('resume',cmd_id=cmd_id)
                    with self.lock:self.state='Running'
                elif action=='stop':
                    if self.source.batch:self.source.command('stop',cmd_id=cmd_id)
                    if self.inspector.failure or not self.inspector.running:
                        self.inspector.close();self.inspector=self.reach(self.open_inspector)
                    self.inspector.submit('reset',identifier=cmd_id).result(timeout=5)
                    with self.lock:
                        self.connected=True;self.returning=False;self.interrupted=False
                        for record in self.records.values():
                            if record['verdict'] is None:record['status']='Aborted'
                        self.waiting.clear();self.inflight=None;self.state='Idle';self.fault=None
                        self.configured=False
                        if self.outcome!='Completed':self.outcome='Aborted'
                        self.export()
                result={'cmd_id':cmd_id,'action':action,'phase':'completion','state':self.state}
                self.event('command_completion',**result)
                self.command_cache[cmd_id]=(request,result)
                return result
            except Exception as exc:
                self.set_fault(str(exc))
                if self.inspector.failure:self.returning=True
                raise
            finally:self.active_command=None

    def receive_part(self,boot,batch,part,count,final):
        with self.lock:
            if batch!=self.batch or not (self.held or self.state in ('Running','Paused')):
                raise RuntimeError('Unexpected part outside the active batch')
            if part in self.records:return
            if count!=self.received+1 or count>self.config['target'] or final!=(count==self.config['target']):
                self.set_fault('Inconsistent production sequence/count');raise RuntimeError(self.fault)
            self.received=count;self.production_finished=final
            record={'batch_id':batch,'producer_boot':boot,'part_id':part,'produced_count':count,
                    'job_id':None,'status':'Queued','verdict':None,'received_ns':time.monotonic_ns(),'completed_ns':None}
            self.records[part]=record
            if len(self.waiting)>=self.config['capacity']:
                record['status']='Queue full — not admitted'
                self.set_fault('Inspection queue full; documented policy is Fault')
                self.export();raise RuntimeError(self.fault)
            self.waiting.append(part)
            self.event('part_queued',part_id=part,batch_id=batch,waiting=len(self.waiting))

    def dispatch(self):
        while self.running:
            try:
                with self.lock:
                    if self.reservation and time.monotonic()>=self.reservation[1]:self.reservation=None
                    self.check_links()
                    if self.connected and self.active_command is None and self.reservation is None and self.state=='Running' and self.inflight is None and self.waiting:
                        self.send_job(self.waiting.popleft())
                time.sleep(.01)
            except Exception as exc:self.set_fault(str(exc));time.sleep(.05)

    def send_job(self,part):
        self.inflight=part;epoch=self.epoch;identifier=self.allocate()
        self.records[part].update(job_id=identifier,status='Inspecting')
        future=self.inspector.submit('inspect',part,identifier=identifier)
        future.add_done_callback(lambda result:self.inspected(part,epoch,result))

    def inspected(self,part,epoch,future):
        with self.lock:
            if epoch!=self.epoch:return
            try:
                result=future.result()
                if result['part_id']!=part or result['identifier']!=self.records[part]['job_id'] or result['verdict'] not in (1,2):
                    raise RuntimeError('Inspection result does not match its job')
                verdict='PASS' if result['verdict']==1 else 'FAIL'
                record=self.records[part];record.update(status='Completed',verdict=verdict,completed_ns=time.monotonic_ns())
                if verdict=='PASS':self.accepted+=1
                else:self.rejected+=1
                self.inflight=None
                self.event('inspection_completed',batch_id=self.batch,part_id=part,job_id=result['identifier'],verdict=verdict)
                if self.production_finished and self.accepted+self.rejected==self.config['target'] and not self.waiting:
                    self.state='Idle';self.outcome='Completed';self.configured=False
                    self.event('batch_completed',batch_id=self.batch,target=self.config['target'],accepted=self.accepted,rejected=self.rejected)
                    self.export()
            except OSError:pass     # The link to B ended. check_links sees it and keeps the batch.
            except Exception as exc:self.set_fault(str(exc))

    def export(self):
        if not self.batch:return
        with (self.folder/f'batch-{self.batch}.csv').open('w',newline='',encoding='utf-8') as file:
            fields=['batch_id','producer_boot','part_id','produced_count','job_id','status','verdict','received_ns','completed_ns']
            writer=csv.DictWriter(file,fieldnames=fields);writer.writeheader();writer.writerows(self.records.values())

    def snapshot(self):
        with self.lock:
            return {'mode':self.mode,'state':self.state,'connected':self.connected,'configured':self.configured,'fault':self.fault,
                    'batch_id':self.batch,'config':dict(self.config),'produced':self.received,
                    'inspected':self.accepted+self.rejected,'accepted':self.accepted,'rejected':self.rejected,
                    'waiting':len(self.waiting),'inflight':self.inflight,'outcome':self.outcome,
                    'serial_port':self.serial_port,'inspector_host':self.host,'link':self.link,
                    'firmware':self.firmware,'update':dict(self.update) if self.update else None,
                    'power':dict(self.power),'asleep':dict(self.asleep) if self.asleep else None,
                    'waking':self.waking,'returning':self.returning,'batch_waits':bool(self.held),
                    'encrypted':bool(self.connected and getattr(self.inspector,'encrypted',False)),
                    'events':list(self.events)[-35:],'parts':list(self.records.values())[-100:]}

    def close(self):
        self.running=False;self.dispatcher.join(timeout=2);self.recovery.join(timeout=2)
        self.disconnect();self.event_file.close()
