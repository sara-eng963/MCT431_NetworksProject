from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT

ROOT=Path(__file__).resolve().parents[2]
WORK=ROOT/'.tools/report-work'
OUT=ROOT/'output/report'
OUT.mkdir(parents=True,exist_ok=True)
font=lambda size:ImageFont.truetype('C:/Windows/Fonts/arial.ttf',size)
im=Image.new('RGB',(1800,800),'white'); dr=ImageDraw.Draw(im)
def box(x,y,w,h,title,body):
    dr.rounded_rectangle((x,y,x+w,y+h),radius=18,fill='#eef3f7',outline='#5c7184',width=3)
    dr.text((x+w/2,y+34),title,font=font(31),fill='#101820',anchor='mm')
    dr.multiline_text((x+w/2,y+105),body,font=font(25),fill='#263b4a',anchor='mm',align='center',spacing=10)
def arrow(a,b,label,pos):
    dr.line((a,b),fill='#24577a',width=5)
    import math
    t=math.atan2(b[1]-a[1],b[0]-a[0]); L=18
    dr.polygon([b,(b[0]-L*math.cos(t-.5),b[1]-L*math.sin(t-.5)),(b[0]-L*math.cos(t+.5),b[1]-L*math.sin(t+.5))],fill='#24577a')
    dr.text(pos,label,font=font(25),fill='#163e5a',anchor='mm',align='center')
box(40,50,470,180,'Operator PC','Browser interface\nCommands and live status')
box(1030,50,700,180,'Gateway PC','Python server and bounded queue\nScheduler and result logging')
box(80,535,500,180,'ESP32 A','Virtual production\nPart IDs and cycle timer')
box(1120,535,570,180,'ESP32 B','Timed inspection\nPASS or FAIL computed here')
arrow((510,103),(1030,103),'HTTP commands',(770,70))
arrow((1030,185),(510,185),'WebSocket status',(770,220))
arrow((1100,230),(470,535),'USB serial\nSLIP and ATR with CRC',(605,365))
arrow((470,550),(1100,245),'',(820,480))
arrow((1400,230),(1400,535),'Wi Fi TCP\nLength prefix',(1540,375))
arrow((1350,535),(1350,230),'',(1340,380))
dr.text((900,765),'B may use the operator PC USB for power   No wires connect A directly to B',font=font(25),fill='#263b4a',anchor='mm')
im.save(WORK/'two_pc_architecture.png')
screen=Image.open(ROOT/'logs/milestone1-20261118/dashboard/desktop.png')
screen.crop((64,415,1216,804)).save(WORK/'settings.png')
screen.crop((64,824,1216,960)).save(WORK/'counts.png')
screen.crop((64,964,683,1322)).save(WORK/'parts.png')

d=Document(); sec=d.sections[0]
d.settings.odd_and_even_pages_header_footer=False
sec.different_first_page_header_footer=False
sec.page_width=Inches(8.5); sec.page_height=Inches(11)
sec.top_margin=sec.bottom_margin=Inches(.65); sec.left_margin=sec.right_margin=Inches(.75)
for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Caption']:
    s=d.styles[name]; s.font.name='Calibri'; s.font.color.rgb=RGBColor(0,0,0)
normal=d.styles['Normal'];normal.font.size=Pt(11);normal.paragraph_format.space_after=Pt(7);normal.paragraph_format.line_spacing=1.08
d.styles['Title'].font.size=Pt(28)
d.styles['Heading 1'].font.size=Pt(20)
d.styles['Heading 2'].font.size=Pt(13)
d.styles['Caption'].font.size=Pt(9);d.styles['Caption'].font.italic=True
header=sec.header.paragraphs[0];header.text='MCT431   |   Team 13   |   Milestone 1';header.style='Caption'
footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
footer.add_run('Team 13   •   ')
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
def p(text,style=None):return d.add_paragraph(text,style)
def h(text):d.add_heading(text,2)
def page(title):
    a=d.add_heading(title,1);a.paragraph_format.page_break_before=True
def pic(path,width,caption):
    a=d.add_paragraph();a.alignment=1;a.add_run().add_picture(str(path),width=Inches(width));a.paragraph_format.space_after=Pt(3)
    p(caption,'Caption')
def code(text):
    a=p(text);a.paragraph_format.line_spacing=1
    for r in a.runs:r.font.name='Consolas';r.font.size=Pt(9)
def table(headers,rows,widths):
    t=d.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    for c,w in zip(t.columns,widths):c.width=Inches(w)
    for c,v in zip(t.rows[0].cells,headers):c.text=v
    for row in rows:
        for c,v in zip(t.add_row().cells,row):c.text=str(v)
    for i,row in enumerate(t.rows):
        for j,c in enumerate(row.cells):
            c.width=Inches(widths[j]);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr=c._tc.get_or_add_tcPr();b=OxmlElement('w:tcBorders')
            for side in ['top','left','bottom','right']:
                e=OxmlElement('w:'+side);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'5');e.set(qn('w:color'),'D9D9D9');b.append(e)
            pr.append(b);margin=OxmlElement('w:tcMar')
            for side in ['top','left','bottom','right']:
                e=OxmlElement('w:'+side);e.set(qn('w:w'),'80');e.set(qn('w:type'),'dxa');margin.append(e)
            pr.append(margin)
            shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'233E54' if i==0 else ('F0F4F7' if i%2 else 'FFFFFF'));pr.append(shade)
            for a in c.paragraphs:
                a.paragraph_format.space_after=Pt(2);a.paragraph_format.line_spacing=1.04
                for r in a.runs:
                    r.font.size=Pt(10)
                    if i==0:r.bold=True;r.font.color.rgb=RGBColor(255,255,255)
        if i==0:
            e=OxmlElement('w:tblHeader');row._tr.get_or_add_trPr().append(e)
    p('') .paragraph_format.space_after=Pt(0)

p('MCT431 Milestone One Project Report','Title')
p('Multi Protocol Production and Inspection Network','Subtitle')
p('Industrial Networks  •  Fall 2026\nTeam 13  •  18 November 2026')
table(['Student name','Student ID'],[
('Sara Ahmed Abdelrahman','23P0307'),('Malak Ahmed Hassan','23P0130'),('Omar Mohamed El-Abd','23P0037'),('Ali Wael Ali','23P0324'),('Kareem Ahmed Salah Aldeen','23P0162')],[5,2])
h('Abstract')
p('This report documents a working Milestone 1 production and inspection application using two physical ESP32 boards, a Python gateway and a browser operator interface. ESP32 A creates identified virtual parts and reports them over framed USB serial. The gateway queues each part and sends an inspection job to ESP32 B over Wi Fi TCP. B computes a deterministic, configurable verdict and returns the matching result. HTTP commands control operation, while WebSocket messages update the browser.')
p('Six recorded hardware acceptance scenarios passed, including queue overflow and recovery. The host test suite also passed all 45 tests. A later LAN session demonstrated access from a separate operator laptop and a completed 30 part batch. The evidence includes actual browser screenshots, CSV records, serial logs and a focused annotated packet capture.')
h('Scope')
p('The work covers the Working Application milestone. Formal protocol benchmarks, MQTT authentication, UDP and Modbus TCP belong to Milestone 2 and are not claimed here. The manufacturing process uses software counters and timers; no physical product or sensor is required.')

page('1 System architecture')
p('The operator selects settings and issues commands from a browser. The gateway coordinates both stations and owns the inspection queue. A produces parts; B alone calculates inspection verdicts. Communication is real even though the manufactured parts are virtual.')
pic(WORK/'two_pc_architecture.png',7,'Figure 1. Two PC demonstration topology. The router supplies the shared network. Arrows show application traffic; B USB supplies power and can also be used for provisioning or serial evidence.')
table(['Component','Implemented responsibility','Main source'],[
('ESP32 A','Cycle timer, unique part IDs, acknowledged serial events','Production_ESP/main'),('Gateway','Queue, scheduler, state, identifiers and logs','Gateway/system.py'),('ESP32 B','Inspection timer and deterministic verdict','Inspection_ESP/main'),('Operator browser','Settings, commands, counts and result table','Gateway/static/index.html')],[1.15,3.55,2.3])
h('Physical connections')
p('A must remain connected to the gateway by a data capable USB cable. B communicates over Wi Fi and may receive USB power from the other laptop or a suitable USB supply. There is no direct wire connection between A and B. Both PCs and B use the same router; B requires a 2.4 GHz network.')
p('The browser and gateway also ran as separate processes on one laptop during development and the six case acceptance suite. The later LAN test used a separate operator PC. COM numbers and DHCP addresses can change: identify the board role again after reconnecting rather than relying on a left or right USB port.')

page('2 Framed USB serial communication')
p('USB serial provides a bidirectional stream of bytes between A and the gateway. A USB to UART bridge carries UART data at 115200 baud, 8 data bits, no parity and one stop bit. A byte stream does not itself identify complete application messages, so the implementation adds SLIP framing around an Application Test Record or ATR.')
h('ATR structure')
table(['Field','Bytes','Meaning in this implementation'],[
('test_id','2','Zero for production traffic'),('seq','4','Transport sequence number'),('payload_len','2','Number of application payload bytes'),('payload','1 to 128','Typed production message'),('crc16','2','CRC of header and payload')],[1.4,.7,4.9])
p('All multibyte integers are big endian. CRC 16 CCITT FALSE uses polynomial 0x1021, initial value 0xFFFF, no reflection and no final XOR. A mismatch causes rejection. CRC detects accidental corruption; it does not authenticate a sender. This milestone reuses the ATR envelope for typed production messages. It does not implement the later fixed payload benchmark matrix.')
h('SLIP framing')
p('SLIP places byte 0xC0 before and after each record. If 0xC0 occurs inside a record it becomes 0xDB 0xDC; an internal 0xDB becomes 0xDB 0xDD. The receiver removes these escapes and recovers one ATR even when a serial read contains a partial frame or several frames.')
code('Application payload → ATR header and CRC → SLIP → USB serial\nUSB serial → SLIP decoder → length and CRC validation → application')
h('Concrete part message')
p('A PART payload contains type, boot_id, batch_id, part_id, produced_count and a final flag. Their sizes are 1 + 4 + 4 + 8 + 4 + 1 = 22 bytes. Adding the ATR header and CRC produces 32 bytes; adding two SLIP delimiters produces at least 34 bytes. Escaped bytes increase the transmitted size.')
p('After logging and accepting a unique part, the gateway returns PART_ACK with the matching boot, batch and part IDs. A keeps at most one unacknowledged part and retries it if necessary. The final flag means production finished; the gateway still waits for all inspections before declaring batch completion.')

page('3 Network messages and acknowledgements')
h('TCP link to ESP32 B')
p('B listens on TCP port 9000. Each application message begins with a two byte big endian payload length, followed by 1 to 128 payload bytes. TCP delivers an ordered byte stream, so the decoder buffers partial messages and extracts multiple messages from a single read. An invalid length closes the connection.')
table(['Message','Payload fields in wire order'],[
('Configure 16','type, boot, cmd_id, batch, inspection_ms, N, K'),('Inspect 17','type, boot, job_id, batch, part_id'),('Reply 18','type, boot, cmd_or_job_id, phase, result, verdict, part_id'),('Heartbeat 19','type, boot'),('Status 20','type, state, boot, batch, last_id, inspection_ms, N, K, reserved'),('Reset 21','type, boot, cmd_id')],[1.5,5.5])
p('Type, state, phase, result and verdict occupy one byte each. The part ID occupies eight bytes. Other listed numeric fields occupy four bytes, including four reserved status bytes. An Inspect payload is 21 bytes and becomes a 23 byte TCP application frame. TCP and IP headers add further network overhead.')
h('Operator link')
p('The browser reserves a unique command ID through POST /api/command-id, then submits an identified command through POST /api/command. HTTP carries Apply settings, Start, Pause, Resume and Stop. A WebSocket at /ws/status publishes live state, queue occupancy, counts and events approximately every 200 ms. HTTP success alone does not prove an inspection finished.')
h('Three distinct events')
table(['Phase','Meaning','Inspection example'],[
('Delivery','The receiving device obtained the message','B reports arrival of job 235'),('Acceptance','The application validated and agreed to act','B accepts the identified job'),('Completion','The requested work actually finished','B returns PASS for job 235 and part 199')],[1.1,3.05,2.85])
p('The gateway preserves the assigned identifiers through its protocol translations. Configure and Stop use their command IDs on the device links. Inspection requests and results retain the job ID and part ID. Start completion confirms the Start operation; a separate batch outcome confirms all parts finished.')

page('4 Production and inspection process')
p('A batch begins with a validated configuration while Idle. The gateway delivers the production target and cycle time to A, and the inspection time and rule parameters to B. Start enables generation. Each identified part enters the gateway waiting queue. When B is available, the gateway removes one waiting part and sends an identified inspection job. B waits the configured interval, calculates the verdict and returns a matching completion.')
table(['Setting','Purpose','Implemented boundary'],[
('Target parts','Number of parts requested','Positive integer'),('Production cycle','Delay between production opportunities','10 to 3600000 ms'),('Inspection time','Timer on B before verdict','10 to 3600000 ms'),('N','Spacing of rejected part IDs','Positive unsigned integer'),('K','Offset added to the part ID','Unsigned integer'),('Waiting capacity','Maximum queued parts excluding active job','1 to 10000')],[1.45,3.1,2.45])
h('Deterministic inspection rule')
code('FAIL when (part_id + K) % N == 0\nPASS otherwise')
p('The percent sign denotes the remainder after division. N sets how frequently IDs fail; K shifts which IDs fail. K is not the position of the rejected part. The firmware uses an equivalent modulo calculation that avoids integer overflow. The decision runs on B using parameters received at runtime, rather than a stored verdict sequence.')
table(['Example with N equal to 5 and K equal to 3','Sum','Verdict'],[
('Part ID 1','4','PASS'),('Part ID 2','5','FAIL'),('Part ID 3','6','PASS'),('Part ID 4','7','PASS'),('Part ID 5','8','PASS'),('Part ID 7','10','FAIL')],[4.7,.7,1.6])
p('This table explains the rule; it is not a test log. Part IDs continue across batches within a boot session, so the first part of a new batch need not have ID 1. Results must be checked against the actual part IDs.')
h('Batch completion')
p('Completed requires the target number to have been produced and inspected, accepted plus rejected to equal the target, an empty waiting queue and no active inspection. A stopped or faulted partial batch is not reported as completed.')

page('5 State handling and safe recovery')
pic(ROOT/'docs/evidence/states.png',4.5,'Figure 2. Application states and transitions. Pause preserves queued work; Stop explicitly aborts the remaining work.')
table(['State','Behavior'],[
('Idle','Configure a new batch; no new parts are generated.'),('Running','Generate, queue and inspect identified parts.'),('Paused','Hold new production and dispatch; allow an active inspection to finish.'),('Fault','Stop normal progress and retain an incomplete outcome until explicit recovery.')],[1.1,5.9])
h('Queue and connectivity policy')
p('The waiting queue excludes the active inspection. If a new unique part arrives when the waiting queue is full, the gateway raises Fault rather than silently discarding it. It withholds that part acknowledgement and stops normal heartbeat activity so device timeout logic also brings active work to a safe state. Stop aborts remaining work and returns the system to Idle; a fresh configuration is required.')
table(['Mechanism','Configured behavior'],[
('Heartbeat','Every 500 ms; device active timeout 3 s'),('Gateway stale status','3.5 s without fresh device status'),('Part acknowledgement','500 ms retry interval; four total transmissions'),('Command acknowledgement','750 ms retry interval; four total transmissions'),('Inspection deadline','Configured inspection duration plus 4 s')],[2.3,4.7])
p('Identical retries reuse the same identifier and replay the cached result without repeating work. Conflicting reuse and older identifiers are rejected. Boot and batch identity prevent old results being accepted as a new run. Recovery is explicit; durable process restart recovery and automatic continuation of interrupted batches are not implemented.')

page('6 Test cases and recorded results')
p('The final live acceptance suite exercised both physical ESP32s through the gateway on 18 November 2026. The browser and gateway shared one laptop for this suite. The table reports recorded outcomes from acceptance-final/results.json; cycle and inspection values are milliseconds and capacity counts waiting parts.')
table(['Case and settings','Expected behavior','Recorded result'],[
('1 Inspection faster\n12 parts; cycle 200; inspect 50\nN 5, K 0, capacity 8','Complete the batch','PASS\n12 produced\n10 accepted, 2 rejected'),('2 Production faster\n12 parts; cycle 80; inspect 180\nN 3, K 1, capacity 16','Queue work and drain it','PASS\n12 produced\n8 accepted, 4 rejected'),('3 Pause and Resume\n20 parts; cycle 120; inspect 150\nN 7, K 3, capacity 20','Hold queued work and then finish','PASS\n20 produced\n17 accepted, 3 rejected'),('4 Stop\n100 requested; cycle 100; inspect 150\nN 5, K 1, capacity 20','Abort after production begins','PASS\nIdle and Aborted\nNo late verdict counted'),('5 Queue full\n100 requested; cycle 50; inspect 400\nN 4, K 2, capacity 2','Raise Fault and remain incomplete','PASS\nExplicit queue full Fault'),('6 Recover and change rule\n12 parts; cycle 180; inspect 70\nN 4, K 2, capacity 16','Stop to recover and complete a new batch','PASS\n12 produced\n9 accepted, 3 rejected')],[3.0,1.85,2.15])
h('Software verification')
p('The host test suite was rerun during report preparation: 45 tests passed in 11.72 seconds. The sole warning concerned a deprecated Starlette TestClient dependency API; it was not a failing test. The suite covers protocol decoding, malformed input, identifier handling and application control behavior. These host tests complement the recorded hardware runs rather than replacing them.')
h('Observed limitations')
p('The live suite recorded no WebSocket errors. Network and scheduling delays can still grow the queue even when the configured inspection timer is shorter than the production cycle. Capacity must therefore allow for communication overhead. These tests validate application behavior; they do not establish formal latency, goodput or protocol ranking.')

page('7 Application validation plots')
pic(ROOT/'docs/evidence/application-validation.png',7,'Figure 3. Application validation from the recorded status samples and terminal batch events. Time and occupancy axes carry units; these plots describe application operation rather than Milestone 2 protocol benchmarks.')
h('Interpretation')
p('The completed cases account for every target part as accepted or rejected. When production outpaces inspection, waiting work accumulates and later drains. Pause holds queued work while permitting an in flight inspection to finish. Stop terminates the partial batch. With a capacity of two and much slower inspection, the queue reaches its limit and the selected Fault policy is exercised. A subsequent fresh batch completes after explicit recovery.')
p('The plotted counters come from the recorded WebSocket samples; terminal events supply final batch outcomes where a sampling interval did not capture the exact completion instant. Raw samples are retained unchanged in acceptance-final/status.csv.')
h('Separate operator laptop check')
p('A later LAN session recorded a browser client at 192.168.100.22 loading the interface, opening /ws/status and sending successful HTTP connection and command requests. The associated batch 3319905393 completed 30 parts, with 25 accepted and 5 rejected. B communicated at 192.168.100.39 over TCP. This supports operation from a separate operator laptop; the complete six case suite was not repeated from that laptop.')
p('The gateway LAN log and events.jsonl retain this later evidence. A subsequent stale inspection link fault was also logged after completion; historical completed counts should not be interpreted as proof that a disconnected station remains operational.')

page('8 Browser screenshots')
p('The following are crops of the genuine saved desktop screenshot. They are cropped for readability without changing the displayed values. This is a separate three part interface verification run, not one of the six cases in Section 6.')
pic(WORK/'settings.png',7,'Figure 4. Actual browser settings: target 3, production cycle 800 ms, inspection 200 ms, N 2, K 1 and waiting capacity 8. The gateway reports completion of Start command 195.')
pic(WORK/'counts.png',7,'Figure 5. Actual final counters for batch 943025621: 3 produced, 3 inspected, 1 accepted and 2 rejected; no waiting or active inspection remains.')
pic(WORK/'parts.png',4.65,'Figure 6. Actual matching results: part 169 and 171 FAIL; part 170 PASS. With N 2 and K 1, each odd ID fails because adding 1 produces an even number.')
p('The original full screenshot is retained at logs/milestone1-20261118/dashboard/desktop.png. It shows COM7 used during this run. Windows later reassigned the production board to COM3; the saved screenshot records its original state. The interface also passed a narrow viewport screenshot check, with no recorded JavaScript errors.')

page('9 Trace evidence and message integrity')
h('Matching inspection requests and results')
p('The focused packet capture contains 140 packets. The annotation process adds comments to 45 packets and corrects the interface description for the captured raw Wi Fi frames. Verification confirms that packet bytes remain unchanged. One inspection job is fully matched in this focused capture; it is not a complete record of every tested job.')
table(['Evidence','Request','Matching completion'],[
('Focused TCP capture','Frame 101\njob_id 235\npart_id 199','Frame 102\njob_id 235\npart_id 199\nPASS'),('B UART evidence','62 unique received job requests','61 unique completed jobs\nEvery completed verdict has a matching request')],[1.85,2.4,2.75])
p('The UART counts are not expected to match during an abort or interruption: receiving a job does not guarantee it finishes. The evidence check requires every recorded verdict to have its matching request. B emits inspection_request and inspection_completed records from its own firmware, supporting the requirement that the decision is computed on B.')
h('Trace files')
p('Paths in the table are relative to logs/milestone1-20261118.')
table(['Evidence file','Purpose'],[
('capture-final/milestone1.pcapng','Original captured network packets'),('capture-final/milestone1-annotated.pcapng','Annotated copy for inspection in Wireshark'),('capture-final/packet-index.csv','Frame references and identified messages'),('inspector-serial.jsonl','B received requests and computed verdicts'),('serial-*.jsonl and tcp-*.jsonl','Gateway serial frames and TCP application traffic'),('evidence-verification.json','Machine checked identifier and capture checks'),('acceptance-final/status.csv','Raw sampled state and counters'),('acceptance-final/http.json','Test commands and their HTTP responses')],[3.55,3.45])

page('10 Setup source map and conclusion')
h('Reproducing the demonstration')
p('Connect A by USB to the gateway, power B, and join the two laptops and B to the same router. On a fresh gateway checkout, create a Python virtual environment and install requirements.txt. Firmware building also needs requirements-build.txt and the supplied build script. Identify each board before uploading and provision B with scripts/wifi_setup.py if its network has changed.')
code('python -m venv .venv\n.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt\n.\\.venv\\Scripts\\python.exe Gateway/server.py --bind 0.0.0.0 --port 8000')
p('Allow the gateway server through the Windows firewall on the private network. Open http://GATEWAY_IP:8000 on the operator laptop; for local development use http://127.0.0.1:8000. The operator laptop needs a modern browser and network access, with no Python or ESP32 toolchain. Enter the actual A serial port, B IP and TCP port 9000, then connect stations.')
p('Apply a small batch configuration, press Start, and wait for Completed with matching counts. Test Pause and Resume, then Stop on a separate run. To exercise overflow deliberately, use the queue full settings in Section 6. Recover using Stop and apply a fresh configuration. Unplugging A removes the serial production link: the browser can remain open, but it cannot produce a valid new hardware batch.')
h('Implementation map')
table(['Area','Repository source'],[
('ATR CRC and SLIP','Gateway/protocol.py; Production_ESP/main/atr.c and slip.c'),('Production and commands','Production_ESP/main/production.c and controller.c'),('Inspection and TCP framing','Inspection_ESP/main/inspection.c and main.c; Gateway/inspection_protocol.py'),('Queue and scheduling','Gateway/system.py; Gateway/inspection_client.py'),('HTTP and WebSocket interface','Gateway/server.py; Gateway/static/index.html'),('Repeatable checks','scripts/validate_milestone1.py; scripts/verify_evidence.py; tests/')],[2.0,5.0])
h('References and submission evidence')
p('1. MCT431 Project Fall 26.pdf, supplied course description, especially Working Application and assessment requirements.\n2. Team repository: https://github.com/sara-eng963/MCT431_NetworksProject. This report describes the local implemented version and recorded evidence dated 18 November 2026.\n3. Local evidence directory: logs/milestone1-20261118. Setup and protocol notes: docs/MILESTONE1.md and the two protocol specifications. Earlier staged notes may describe an older port assignment or provisioning status; recorded final results govern the claims here.')
p('Milestone 1 has a working end to end application with explicit faults, identified messages and reproducible inspection results. The final protocol comparison and benchmark based choice remain Milestone 2 work. Source code, raw logs and captures should accompany this report for review and the live demonstration.')

d.core_properties.title='MCT431 Milestone One Project Report'
d.core_properties.author='Team 13'
d.core_properties.subject='Working production and inspection application'
for e in list(d.styles.element.iter(qn('w:pBdr'))):
    e.getparent().remove(e)
for e in list(d.element.iter(qn('w:pBdr'))):
    e.getparent().remove(e)
d.save(OUT/'MCT431_Milestone1_Report.docx')
print(OUT/'MCT431_Milestone1_Report.docx')
