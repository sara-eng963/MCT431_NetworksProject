from fastapi.testclient import TestClient
from server import create_app
from test_system import Source,Inspector
from system import ProductionSystem

def test_http_validation_and_websocket_live_status(tmp_path):
    system=ProductionSystem(tmp_path,Source,Inspector)
    try:
        with TestClient(create_app(system)) as client:
            def command(action,values=None):
                identifier=client.post('/api/command-id').json()['cmd_id']
                return client.post('/api/command',json={'cmd_id':identifier,'action':action,'values':values or {}})
            assert client.get('/').status_code==200
            assert client.get('/api/status').json()['state']=='Idle'
            assert client.post('/api/connect',json={'serial_port':'COM7','host':'127.0.0.1'}).status_code==200
            malformed=client.post('/api/command',json={'action':'configure','values':{'target':'not a number'}})
            assert malformed.status_code==422
            assert command('start').status_code==409
            with client.websocket_connect('/ws/status') as ws:
                message=ws.receive_json()
                assert message['connected'] and message['state']=='Idle'
            response=command('configure',{'target':10,'cycle_ms':100,'inspection_ms':200,'n':5,'k':0,'capacity':4})
            assert response.status_code==200 and response.json()['phase']=='completion'
    finally:system.close()

def test_rejected_http_commands_are_logged(tmp_path):
    system=ProductionSystem(tmp_path,Source,Inspector)
    try:
        with TestClient(create_app(system)) as client:
            client.post('/api/connect',json={'serial_port':'COM7','host':'127.0.0.1'})
            client.post('/api/command',json={'action':'start'})
            client.post('/api/command',json={'cmd_id':50,'action':'start'})
            rejected=[item for item in system.snapshot()['events'] if item['event']=='command_rejected']
            assert ['cmd_id' in rejected[0]['reason'],rejected[1]['cmd_id']]==[True,50]
            assert {item['source'] for item in rejected}=={'http'}
    finally:system.close()

def test_page_offers_the_last_stations_that_answered(tmp_path):
    def broken(*args):raise ConnectionError('Production station did not return a valid status')
    setup=tmp_path/'setup.json';setup.write_text('{"host":"10.0.0.5","port":9000,"serial_port":"COM3"}')
    system=ProductionSystem(tmp_path,broken,Inspector)
    try:
        with TestClient(create_app(system,setup_file=setup)) as client:
            wanted={'serial_port':'COM9','host':'127.0.0.1','port':9000,'link':'tcp'}
            assert client.post('/api/connect',json=wanted).status_code==409
            assert client.get('/api/setup').json()['serial_port']=='COM3'
            system.source_factory=Source
            assert client.post('/api/connect',json=wanted).status_code==200
            assert client.get('/api/setup').json()==wanted
    finally:system.close()
