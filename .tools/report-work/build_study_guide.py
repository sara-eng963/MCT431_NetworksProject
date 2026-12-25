from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Flowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/pdf';OUT.mkdir(parents=True,exist_ok=True)
DEST=OUT/'MCT431_Discussion_Study_Guide.pdf'
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='Body',fontName='Helvetica',fontSize=10.5,leading=14,spaceAfter=7))
styles.add(ParagraphStyle(name='SmallBody',parent=styles['Body'],fontSize=9.3,leading=12,spaceAfter=5))
styles.add(ParagraphStyle(name='Cell',fontName='Helvetica',fontSize=9.3,leading=12))
styles.add(ParagraphStyle(name='TableHead',parent=styles['Cell'],fontName='Helvetica-Bold',textColor=colors.white))
styles.add(ParagraphStyle(name='Question',parent=styles['Body'],fontName='Helvetica-Bold',spaceBefore=5,spaceAfter=2))
for name in ['Title','Heading1','Heading2']:
    styles[name].textColor=colors.black
styles['Title'].fontSize=23;styles['Title'].leading=27;styles['Title'].alignment=0
styles['Heading1'].fontSize=19;styles['Heading1'].leading=23;styles['Heading1'].spaceAfter=10
styles['Heading2'].fontSize=12;styles['Heading2'].leading=15;styles['Heading2'].spaceBefore=8;styles['Heading2'].spaceAfter=5
story=[]
def p(text,style='Body'):story.append(Paragraph(text.replace('→',' then '),styles[style]))
def h(text):p(text,'Heading2')
def page(title):story.append(PageBreak());p(title,'Heading1')
def table(head,rows,widths):
    data=[[Paragraph(escape(s),styles['TableHead']) for s in head]]
    data.extend([[Paragraph(escape(str(v)).replace('\n','<br/>'),styles['Cell']) for v in row] for row in rows])
    t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#233E54')),
        ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F0F4F7')]),
        ('GRID',(0,0),(-1,-1),.4,colors.HexColor('#D9D9D9')),
        ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),7),
        ('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story.append(t);story.append(Spacer(1,7))
class Architecture(Flowable):
    def __init__(self):Flowable.__init__(self);self.width=504;self.height=164
    def draw(self):
        c=self.canv
        def box(x,y,w,ht,title,line):
            c.setFillColor(colors.HexColor('#F0F4F7'));c.setStrokeColor(colors.HexColor('#6C8192'));c.roundRect(x,y,w,ht,6,fill=1)
            c.setFillColor(colors.black);c.setFont('Helvetica-Bold',10);c.drawCentredString(x+w/2,y+ht-17,title)
            c.setFont('Helvetica',9);c.drawCentredString(x+w/2,y+12,line)
        def arrow(x1,y1,x2,y2):
            import math
            c.setStrokeColor(colors.HexColor('#24577A'));c.setFillColor(colors.HexColor('#24577A'));c.line(x1,y1,x2,y2)
            a=__import__('math').atan2(y2-y1,x2-x1);q=c.beginPath();q.moveTo(x2,y2)
            q.lineTo(x2-7*math.cos(a-.4),y2-7*math.sin(a-.4));q.lineTo(x2-7*math.cos(a+.4),y2-7*math.sin(a+.4));q.close();c.drawPath(q,fill=1)
        box(0,57,130,48,'Operator PC','Browser control panel')
        box(200,57,130,48,'Gateway PC','Queue and coordination')
        box(382,110,122,48,'ESP32 A','Produces parts')
        box(382,4,122,48,'ESP32 B','Inspects parts')
        arrow(130,90,200,90);arrow(200,70,130,70)
        c.setFillColor(colors.black);c.setFont('Helvetica',8);c.drawCentredString(165,100,'HTTP');c.drawCentredString(165,55,'WebSocket')
        arrow(330,94,382,128);arrow(382,117,330,83)
        arrow(330,77,382,33);arrow(382,22,330,66)
        c.drawCentredString(352,140,'USB serial');c.drawCentredString(353,7,'Wi-Fi TCP')

p('MCT431 Discussion Study Guide','Title')
p('Team 13 | Milestone 1 | Local implementation reviewed 19 November 2026','SmallBody')
p('<b>The idea:</b> we simulate a small factory. ESP32 A makes virtual parts, the gateway manages their waiting line, and ESP32 B inspects them. You control everything from a browser. The parts are software records; the communication between devices is real.')
story.append(Architecture());story.append(Spacer(1,7))
h('Follow one part from start to finish')
for text in [
    '<b>1. Configure:</b> the operator selects the target quantity, production cycle, inspection time, N, K and queue capacity. Apply settings sends them through the gateway to the appropriate board.',
    '<b>2. Start:</b> the browser tells the gateway to start. The gateway commands A through USB serial.',
    '<b>3. Produce:</b> A waits for its cycle timer and creates a Part ID. It reports that part; the gateway records it and sends an acknowledgement.',
    '<b>4. Queue:</b> the gateway holds the part in a waiting line until B is free. Only one inspection is active at a time.',
    '<b>5. Inspect:</b> the gateway sends B an identified job over Wi-Fi TCP. B waits its inspection time and calculates PASS or FAIL.',
    '<b>6. Report:</b> B returns the matching job and part IDs. The gateway updates its counters, saves records and sends the browser a live update.'
]:p(text)
h('What counts as finished')
p('A batch is <b>Completed</b> only when every target part has been produced and inspected, accepted plus rejected equals the target, the queue is empty, and no inspection remains active. Finishing production alone is not enough.')
p('<b>Panel vocabulary:</b> Produced = parts received from A. Waiting = queued parts. Inspected = completed verdicts. Accepted / Rejected = PASS / FAIL counts. <b>In inspection shows a Part ID, not a count.</b> A dash means no active inspection.','SmallBody')

page('2 Communication and operating rules')
table(['Connection','Protocol and purpose'],[
('Browser to gateway','HTTP sends identified commands such as Start, Pause, Resume and Stop.'),
('Gateway to browser','WebSocket keeps a connection open for automatic live status updates.'),
('A to gateway and back','USB serial carries bytes. SLIP frames an ATR containing the application message and CRC.'),
('Gateway to B and back','TCP over Wi-Fi carries jobs, settings, acknowledgements and verdicts. A two-byte length prefix separates messages.')],[147,357])
h('ATR CRC SLIP and ACK in plain language')
p('<b>Payload</b> is the actual information, such as a produced part. <b>ATR</b> organizes it: test_id (2 bytes), seq (4), payload_len (2), payload, then CRC (2). Multibyte numbers are big endian. Production uses test_id 0. The later fixed benchmark payloads are not implemented here.')
p('<b>CRC</b> is a calculated error check over the header and payload. The receiver recalculates it; a mismatch rejects the record. It detects accidental corruption, not product quality or sender identity. The variant is CRC-16/CCITT-FALSE.')
p('<b>SLIP</b> marks record boundaries using byte 0xC0 and escapes marker bytes inside a record. <b>ACK</b> confirms an identified message was received. A byte stream can arrive in pieces, so both serial and TCP require application framing.')
h('Delivery acceptance and completion are different')
p('<b>Delivery:</b> B received the job. <b>Acceptance:</b> B validated it and agreed to inspect. <b>Completion:</b> the timer finished and B returned an explicit verdict. A successful TCP send or HTTP response is not an inspection result.')
h('Inspection rule and example')
p('<font name="Courier">FAIL when (part_id + K) % N == 0; otherwise PASS.</font><br/>N controls the spacing of rejected IDs. K adds an offset; it is not the rejected position. For <b>N = 5, K = 3</b>, ID 2 fails because 2 + 3 = 5, while ID 3 passes because 3 + 3 = 6. ID 7 also fails. B computes this using runtime parameters. IDs continue across batches within a boot session.')
table(['State','Meaning'],[
('Idle','Ready for a fresh configuration; no new production.'),('Running','Produce, queue and inspect.'),
('Paused','Hold new production and queued dispatch. An active inspection may finish.'),
('Fault','Normal progress stops. The batch is not completed; recover explicitly.')],[85,419])
p('<b>Queue full:</b> raise Fault; do not silently drop parts. Capacity excludes the active inspection. <b>Stop:</b> abort remaining work, return to Idle, and require fresh configuration. <b>Protection:</b> IDs reject duplicates/stale results; heartbeats detect missing devices; retries are bounded. Part ACK retries: 500 ms, four transmissions. Command retries: 750 ms, four transmissions. Gateway stale status: 3.5 s.','SmallBody')

page('3 Main source files to understand')
p('Paths are relative to the project folder. In C, <b>.c implements behavior</b>; its <b>.h declares functions, structures and constants</b>. Read the main files first, then follow the functions they call.','SmallBody')
table(['Location and file','Responsibility'],[
('Production_ESP/main/main.c','A entry point. Starts UART and the periodic receive/controller loop.'),
('production.c / production.h','Production timer, target quantity, Part IDs and production states; header defines production data and functions.'),
('controller.c / controller.h','A command validation, acknowledgements, duplicate protection, part retries and heartbeat handling; header defines controller/messages.'),
('atr.c / atr.h','Encode/decode ATR records and calculate/check CRC; header defines the record format and API.'),
('slip.c / slip.h','Encode/decode SLIP frames and escapes; header declares the framing API.'),
('serial_link.c / serial_link.h','UART setup and framed ATR transmission/reception; header declares serial functions.'),
('Inspection_ESP/main/main.c','B entry point. USB Wi-Fi setup, saved credentials, Wi-Fi connection, TCP framing/server and serial evidence.'),
('inspection.c / inspection.h','Inspection timer and PASS/FAIL rule, identified replies, duplicate handling and timeout; header defines station state/messages.'),
('Gateway/system.py','Whole-system manager: waiting queue, one-job scheduler, batch state, counters, faults and CSV export.'),
('Gateway/server.py','HTTP endpoints, WebSocket live status and browser page serving.'),
('Gateway/protocol.py','Python message structures, ATR/CRC and SLIP for A.'),
('Gateway/production_cli.py','A serial communication, identified commands, retries, parts and logs; also a standalone console.'),
('Gateway/serial_receiver.py','Compatibility launcher forwarding older receiver commands to production_cli.py.'),
('Gateway/inspection_protocol.py','B binary message structures and two-byte TCP length framing.'),
('Gateway/inspection_client.py','TCP connection to B, settings/jobs, phase acknowledgements, result matching and deadlines.'),
('Gateway/static/index.html','Browser layout, styling and JavaScript. Sends HTTP commands and renders WebSocket status.')],[204,300])
h('A useful route through the code')
p('Browser button in <b>index.html</b> → HTTP endpoint in <b>server.py</b> → batch coordination in <b>system.py</b> → device communication client → firmware controller or inspection logic. The result returns through the clients to system.py, then through server.py to the browser.','SmallBody')
p('<b>Where is the verdict calculated?</b> Inspection_ESP/main/inspection.c, in inspection_tick. <b>Where is the queue?</b> Gateway/system.py. <b>Where is the production timer?</b> Production_ESP/main/production.c.','SmallBody')

page('4 Supporting files and test tools')
p('These files help launch, build and demonstrate the project. Most are not involved in each normal production cycle.','SmallBody')
table(['File under scripts','Purpose'],[
('start_project.ps1','Every-start Wi-Fi popup, gateway launch/reuse, results terminal and browser.'),
('wifi_setup.py','Enter B USB port and network credentials; replaces saved network and reports B IP.'),
('provision_inspector.py','Terminal alternative to the Wi-Fi setup popup.'),
('gateway_monitor.py','Read-only terminal showing the same live status as the browser.'),
('build.ps1','Build either ESP32 firmware and optionally upload it.'),
('hardware_smoke.py / inspection_smoke.py','Basic real-board checks of A / B respectively.'),
('validate_milestone1.py','Six integrated real-hardware acceptance scenarios.'),
('qa_dashboard.py','Browser control/layout checks and screenshots.'),
('log_inspector.py','Records B received jobs and computed verdicts through USB.'),
('capture_milestone1.ps1','Captures actual network traffic.'),
('annotate_capture.py','Adds packet comments and indexes identified exchanges.'),
('verify_evidence.py','Checks request/verdict matching and capture-byte preservation.'),
('plot_milestone1.py / draw_diagrams.py','Generate application-result plots / architecture and state diagrams.'),
('package_milestone1.py','Packages source and evidence into a submission ZIP.')],[222,282])
h('Tests and build settings')
p('<b>tests/test_protocol.py:</b> ATR/SLIP checks. <b>test_gateway.py:</b> A client behavior. <b>test_inspection.py:</b> B protocol/logic. <b>test_integration.py:</b> Python gateway with compiled C controller. <b>test_system.py:</b> queue, states and batches. <b>test_server.py:</b> HTTP/WebSocket. <b>test_native.py:</b> compiles/runs C tests.','SmallBody')
p('<b>tests/controller_bridge.c</b> and <b>inspection_bridge.c</b> expose firmware logic to Python tests. <b>conftest.py</b> sets test imports. In <b>Production_ESP/tests</b>: test_atr_crc, test_atr_encode, test_atr_decode, test_slip_encode, test_slip_decode, test_protocol_roundtrip and test_controller are C checks of the named functions.','SmallBody')
p('<b>CMakeLists.txt:</b> source files and ESP-IDF components. <b>platformio.ini:</b> board/framework/tool settings. <b>sdkconfig/defaults:</b> firmware options. <b>requirements.txt:</b> runtime Python packages; <b>requirements-dev.txt:</b> test/plot tools; <b>requirements-build.txt:</b> PlatformIO. <b>.gitignore:</b> excludes local/generated files. <b>.clangd:</b> editor configuration.','SmallBody')
p('<b>docs:</b> setup/protocol explanations and diagrams. <b>logs:</b> CSV, JSONL, packet captures and screenshots. <b>.tools / .venv / .pio:</b> local tools, Python environment and generated builds. They are not the main application source.','SmallBody')

page('5 Discussion questions and startup')
questions=[
('What did you build?','A software production-and-inspection factory using two ESP32s, a gateway and an operator browser, with real wired and wireless communication.'),
('Why is there a gateway?','It bridges the different links, manages the queue, dispatches jobs, checks identity and tracks the complete batch.'),
('Why do you need IDs and acknowledgements?','IDs match commands/jobs to replies and prevent duplicate execution. ACKs confirm receipt/acceptance; completion reports the actual result.'),
('What happens if A is unplugged?','New production communication stops and the system faults. The browser can remain open with old counts; that is not a successful new batch.'),
('What happens if production is faster than inspection?','Waiting parts accumulate. If waiting capacity is reached when another part arrives, the documented policy raises Fault.'),
('Why use both SLIP and a TCP length prefix?','Both links carry byte streams. SLIP separates serial records; the length prefix separates TCP application messages.'),
('Why is B IP not the browser address?','B serves the inspection protocol on port 9000. The gateway serves the operator website on port 8000.'),
('What did Sara originally contribute?','The production/serial foundation: production logic, ATR/CRC, SLIP, UART, the original Python receiver and protocol tests. Later work integrated B, the queue and browser controls.')]
for q,a in questions:p(q,'Question');p(a,'SmallBody')
h('Startup on a phone hotspot')
p('1. Enable a <b>2.4 GHz hotspot</b>; connect both laptops. Connect A and B by USB to the gateway for setup.<br/>2. In the project terminal run <font name="Courier">.\\scripts\\start_project.ps1</font>.<br/>3. Select B USB port, enter hotspot credentials, save/connect, then close the popup after success.<br/>4. On the operator PC open <b>http://GATEWAY_IP:8000</b>. Inside the panel enter <b>A USB port</b>, <b>B IP</b> and <b>9000</b>.<br/>5. Connect stations → Apply settings → Start. Watch both the browser and gateway results terminal.','SmallBody')
p('<b>Addresses change:</b> read the new B address from setup and the gateway address from its network settings. COM numbers can change too. No Internet is needed for local operation. A must keep its USB data link; B can be powered elsewhere after setup. Error 10048 means port 8000 is already occupied; do not start a second server.','SmallBody')
h('Evidence and scope to describe honestly')
p('<b>Recorded baseline:</b> 45 host tests and six hardware cases passed: inspection faster, production faster with room, Pause/Resume, Stop, queue-full Fault and recovery. Logs, CSVs, browser screenshots and annotated captures are retained. The later every-start network setup update is separate from that original six-case run.<br/><b>Milestone 1 only:</b> no formal protocol benchmark comparison, MQTT authentication, UDP or Modbus implementation. Do not claim these are finished.','SmallBody')

def decorate(c,doc):
    c.saveState();c.setFont('Helvetica',8);c.setFillColor(colors.HexColor('#52616E'))
    c.drawString(54,letter[1]-34,'MCT431  |  TEAM 13  |  DISCUSSION REVISION')
    c.drawRightString(letter[0]-54,31,str(doc.page));c.restoreState()
SimpleDocTemplate(str(DEST),pagesize=letter,leftMargin=54,rightMargin=54,topMargin=51,bottomMargin=49,
                  title='MCT431 Discussion Study Guide',author='Team 13').build(story,onFirstPage=decorate,onLaterPages=decorate)
print(DEST)
