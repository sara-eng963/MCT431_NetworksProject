from pathlib import Path
from io import BytesIO
from PIL import Image
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[2]
SOURCE=Path('C:/Users/aliwa/OneDrive/Desktop/Networks/MCT431 Technical Report Updated.docx')
OUT=ROOT/'output/report';OUT.mkdir(exist_ok=True,parents=True)
DEST=OUT/'MCT431_Technical_Report_Revised.docx'
d=Document(SOURCE);paras=list(d.paragraphs);tables=list(d.tables)
def replace(index,text):
    p=paras[index];p.clear();p.add_run(text);return p
def after(p,text,style='Normal'):
    e=OxmlElement('w:p');p._p.addnext(e)
    from docx.text.paragraph import Paragraph
    a=Paragraph(e,p._parent);a.style=style;a.add_run(text);return a
def remove(e):e.getparent().remove(e)

# Local corrections preserve the original report structure and evidence images.
replace(30,'The core application and original acceptance evidence are preserved in repository snapshot b5d6948, dated 18 November 2026. The six-case suite, packet capture and original serial logs belong to that baseline. Subsequent local changes added a gateway results terminal and a startup launcher that reopens Wi-Fi setup and can replace B\'s saved network. The interface screenshots in Section VII show later operation; they are not evidence that those changes were included in b5d6948. The report separates these versions when describing setup and results.')
after(paras[26],'This report covers Milestone 1, the Working Application. Formal protocol benchmarking, MQTT authentication, UDP and Modbus TCP are Milestone 2 work and have not been implemented. The protocol rationale here explains the selected Milestone 1 links; it is not a benchmark-based ranking of alternatives.')
replace(45,'A normal batch finishes only when produced = inspected = target, accepted + rejected = inspected, the waiting queue is empty, and no inspection remains active. ESP32 A marking its last part does not itself mean inspection is complete. If the last active inspection completes while the gateway is Paused and these conditions are met, the batch returns to Idle with a Completed outcome.')
replace(53,'Operations are Configure = 1, Start = 2, Pause = 3, Resume = 4, and Stop = 5. Configure sends the target count in arg0 and the production cycle in milliseconds in arg1; other operations require zero arguments. A\'s production state codes are Idle = 0, Running = 1, Paused = 2, and Fault = 3. Result codes are OK = 0, Invalid = 1, State = 2, Stale = 3, and Conflict = 4.')
replace(56,'ESP32 B listens on TCP port 9000. Each application message begins with a two-byte unsigned big-endian length followed by 1 to 128 body bytes. B closes the connection if the length is invalid. Its incremental receive loop handles a message split across TCP reads and multiple messages arriving together, because TCP does not preserve application message boundaries.')
replace(71,'Each device accepts increasing request IDs within its boot session and caches its most recent request and outcome. A duplicate of that request with identical content replays the cached response without re-execution. A conflicting reuse is rejected, and older IDs are rejected rather than executed again. Only the latest outcome is replayable; duplicate suppression does not provide durable recovery across a restart.')
replace(80,'The target-50 settings view and the 60-part completion result are separate GUI observations. The latter is corroborated by batch-2436490721.csv in the later screenshot evidence directory listed in Section XII: 60 completed records, 48 PASS and 12 FAIL, with no waiting or active inspection.')
replace(81,'POST /api/command-id reserves an ID; POST /api/command sends action, values and cmd_id. Successful identical retries replay cached outcomes; conflicting reuse is rejected. GET /api/status returns a snapshot; /ws/status streams about every 200 ms. In inspection shows the active Part ID. The browser uses gateway port 8000; B uses inspection port 9000.')
replace(89,'The automated suite was rerun during this report review on 19 November 2026: all 45 tests passed. One Starlette TestClient deprecation warning was emitted; it was not a test failure. The sources cover framing, CRC, commands, inspection rules, duplicate and stale handling, states, queues, late results and HTTP/WebSocket behavior. These host/native/API tests complement the recorded physical-board suite; they do not repeat all hardware scenarios.')
replace(111,'The original B-side evidence contains 62 unique inspection requests and 61 unique completed jobs, with a matching request for every completion. An accepted request need not finish if the work is aborted or interrupted. Rechecking the original and annotated captures confirms all 140 packet byte sequences are preserved. The focused capture contains one fully matched inspection job, not a complete packet trace of every verdict. Cached replies can create repeated log lines, so line counts are not unique inspection counts.')
replace(113,'Use two ESP32 boards, USB data cables, two Windows PCs and a shared 2.4 GHz router or phone hotspot. A needs its USB data connection to the gateway; B and both PCs share the local network. Internet access is unnecessary. Run commands in PowerShell from the repository root; replace A_PORT, B_PORT and B_IP with the current values.')
replace(116,'Identify the boards before flashing: A has MAC f4:2d:c9:86:f5:08 and B has MAC 3c:8a:1f:b0:4b:a8. COM numbers can change after reconnection. The build wrapper handles Windows ESP-IDF path restrictions. Wi-Fi credentials are sent locally by USB and stored on B, not committed to the repository. Close any other application using B\'s serial port before setup. With the updated firmware, B offers a five-second setup window when credentials are already saved; the GUI resets B and submits replacement credentials in that window. Otherwise B reuses its saved network.')
replace(118,'.\\scripts\\start_project.ps1')
replace(119,'For the current local startup workflow, enable the hotspot or router, join both PCs, and connect B by USB. Run the launcher above, select B\'s port, enter the network credentials, and close the popup after Connected appears. The launcher starts or reuses the gateway and opens the browser and terminal results view. On the operator PC, open http://GATEWAY_LAN_IP:8000 using the gateway\'s new network address. Enter A\'s serial port, B\'s reported IP and inspection port 9000; connect stations, apply settings and Start. The B address is not the browser website address. Firewall access to TCP 8000 may be needed on the gateway\'s private network.')
manual_intro=after(paras[119],'For the original baseline or a manual launch, run the command below once. If port 8000 is already occupied by the gateway, reuse it instead of starting a second server. The local development browser can use http://127.0.0.1:8000.','Normal')
manual=after(manual_intro,'.\\.venv\\Scripts\\python.exe Gateway/server.py --bind 0.0.0.0 --port 8000')
replace(122,'Run the standalone inspection smoke test before connecting the gateway to B, because B accepts one TCP client. For the integrated hardware validator, keep the gateway HTTP server running and run the command below in another terminal. The validator uses HTTP and WebSocket to that server; the gateway owns the actual serial and TCP device links. It starts and aborts batches, so do not operate the browser controls concurrently.')
validation=after(paras[122],'.\\.venv\\Scripts\\python.exe scripts/validate_milestone1.py --serial A_PORT --inspector B_IP --output logs/acceptance-new')
replace(123,'The validator writes HTTP records, sampled status CSV and case results to its output folder. Retain these with device logs and captures to trace each part through inspection to its final verdict.')
replace(124,'XII Conclusions and implementation limits')
remove(tables[12]._tbl);remove(paras[129]._p)
for p in paras[130:]:
    if not p.text.strip() and not p._p.xpath('.//w:drawing'):remove(p._p)

# Consistent heading wording with the existing Roman numeral organization.
heading_replacements={23:'I I Functional requirements and implementation',25:'I II Implemented system functionality',27:'I III Communication protocol rationale',29:'I IV Implementation baseline and evidence',36:'II I Hardware and network configuration',50:'IV I Production payload definitions',59:'V I Runtime inspection rule',62:'V II Inspection transaction sequence',68:'VI I Timeouts and bounded retries',70:'VI II Duplicate suppression and stale results',86:'VIII I Separate operator workstation validation',88:'VIII II Automated test coverage',95:'IX I Queue behavior under different timings',99:'IX II Measurement limitations',106:'X I Serial framing and acknowledgement phases',110:'X II Trace consistency and capture coverage',114:'XI I Firmware build and network setup',117:'XI II Gateway startup and batch execution',120:'XI III Test execution and evidence collection',127:'XII I Technical limitations'}
for i,text in heading_replacements.items():replace(i,text.split(' ',2)[2])

# Improve the completeness of the original acceptance matrix without changing results.
tables[9].rows[1].cells[1].text='12 parts; cycle 200 ms; inspection 50 ms; N = 5, K = 0; capacity 8'
tables[9].rows[3].cells[1].text='20 parts; cycle 120 ms; inspection 150 ms; N = 7, K = 3; capacity 20'
tables[9].rows[4].cells[1].text='100-part target; cycle 100 ms; inspection 150 ms; N = 5, K = 1; capacity 20; Stop after at least 3 parts'
tables[9].rows[5].cells[1].text='100-part target; cycle 50 ms; inspection 400 ms; N = 4, K = 2; capacity 2'
tables[4].rows[1].cells[2].text='Zero for current production records; nonzero run IDs are reserved for later benchmarking'

# Add a concise evidence index rather than unsupported external claims.
d.add_heading('Source and evidence references',2)
d.add_paragraph('Protocol and behavioral claims were checked against the supplied project brief and local source. Recorded results were checked against the files below. Screenshots are retained from the supplied report and are not regenerated test evidence.')
refs=d.add_table(rows=1,cols=2)
refs.rows[0].cells[0].text='Source';refs.rows[0].cells[1].text='Location or evidence'
for title,text in [
('Project requirements','MCT431 Project Fall 26.pdf, Milestone 1 Working Application and common requirements.'),
('Implementation','Gateway/system.py, protocol.py, production_cli.py, inspection_protocol.py, inspection_client.py and server.py; Production_ESP/main; Inspection_ESP/main.'),
('Original acceptance suite','logs/milestone1-20261118/acceptance-final/results.json, http.json and status.csv; matching per-batch CSV files.'),
('Packet and serial examples','logs/milestone1-20261118/capture-final; inspector-serial.jsonl; serial-1794984534484209000.jsonl.'),
('Separate operator run','logs/milestone1-20261118/batch-3319905393.csv and gateway LAN access records.'),
('Later screenshot run','logs/milestone1-1795036146090865700/batch-2436490721.csv.'),
('Repository baseline','https://github.com/sara-eng963/MCT431_NetworksProject — commit b5d6948. Startup/network changes described here are later local additions.')]:
    row=refs.add_row();row.cells[0].text=title;row.cells[1].text=text

# Cover: retain the supplied logo, names and identifiers, with natural proportions.
logo=ROOT/'.tools/report-work/review-input/paragraph-0-0.png'
paras[0].clear();paras[0].style='Normal';paras[0].alignment=WD_ALIGN_PARAGRAPH.CENTER
paras[0].add_run().add_picture(str(logo),width=Inches(1.05))
replace(1,'MCT431 Industrial Networks');paras[1].alignment=WD_ALIGN_PARAGRAPH.CENTER
replace(2,'Milestone One Working Application');paras[2].style='Subtitle';paras[2].alignment=WD_ALIGN_PARAGRAPH.CENTER
replace(3,'Multi Protocol Production\nand Inspection Network');paras[3].style='Title';paras[3].alignment=WD_ALIGN_PARAGRAPH.CENTER
replace(4,'Team 13  |  Fall 2026\nRevised 19 November 2026');paras[4].alignment=WD_ALIGN_PARAGRAPH.CENTER
replace(6,'Contents');paras[6].style='Title';paras[6].paragraph_format.page_break_before=True

# Replace the old field with a valid automatically updated table of contents.
for i in range(8,19):remove(paras[i]._p)
toc=paras[7];toc.clear();toc.style='Normal'
for kind in ('begin','instruction','separate','text','end'):
    run=OxmlElement('w:r')
    if kind=='instruction':
        e=OxmlElement('w:instrText');e.set(qn('xml:space'),'preserve');e.text=' TOC \\o "1-1" \\h \\z '
    elif kind=='text':e=OxmlElement('w:t');e.text='Update the contents field in Word.'
    else:e=OxmlElement('w:fldChar');e.set(qn('w:fldCharType'),kind)
    run.append(e);toc._p.append(run)

# Typography and page geometry: preserve the supplied A4 report format.
normal=d.styles['Normal'];normal.font.name='Calibri';normal.font.size=Pt(11)
normal.paragraph_format.line_spacing=1.08;normal.paragraph_format.space_after=Pt(6)
normal.paragraph_format.keep_with_next=False;normal.paragraph_format.widow_control=True
for style,size in [('Title',25),('Subtitle',13),('Heading 1',18),('Heading 2',12),('Caption',9)]:
    s=d.styles[style];s.font.name='Calibri';s.font.size=Pt(size);s.font.color.rgb=RGBColor(0,0,0)
    s.paragraph_format.space_before=Pt(10 if style=='Heading 2' else 0)
    s.paragraph_format.space_after=Pt(6)
    if style.startswith('Heading'):s.font.bold=True;s.paragraph_format.keep_with_next=True
    if style=='Caption':s.font.italic=True;s.font.bold=False
d.styles['Heading 1'].paragraph_format.page_break_before=True
d.styles['Title'].paragraph_format.keep_with_next=True
for sec in d.sections:
    sec.top_margin=Inches(.7);sec.bottom_margin=Inches(.7);sec.left_margin=sec.right_margin=Inches(.75)
    sec.header_distance=sec.footer_distance=Inches(.3);sec.different_first_page_header_footer=True
    for par in sec.header.paragraphs:par.clear()
    hp=sec.header.paragraphs[0];hp.text='MCT431 Industrial Networks   |   Team 13   |   Milestone 1'
    hp.style='Normal'
    for r in hp.runs:r.font.size=Pt(9);r.font.color.rgb=RGBColor(0,0,0)
    for par in sec.footer.paragraphs:par.clear()
    fp=sec.footer.paragraphs[0];fp.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    fp.add_run('Team 13   |   ')
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');fp._p.append(field)
d.settings.odd_and_even_pages_header_footer=False

# Remove inherited manual formatting that causes inconsistent spacing and blue rules.
for p in d.paragraphs:
    for b in list(p._p.xpath('.//w:br')):
        if b.get(qn('w:type'))=='page':remove(b)
    p.paragraph_format.left_indent=Pt(0);p.paragraph_format.right_indent=Pt(0)
    p.paragraph_format.first_line_indent=Pt(0)
    if not p.style.name.startswith('Heading') and p not in (paras[6],):p.paragraph_format.page_break_before=None
    if p.style.name=='Heading 1':p.paragraph_format.page_break_before=True
    if p.style.name=='Normal':
        p.paragraph_format.line_spacing=1.08;p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(6)
        p.paragraph_format.keep_with_next=False;p.paragraph_format.keep_together=False
    elif p.style.name=='Caption':
        p.paragraph_format.space_before=Pt(2);p.paragraph_format.space_after=Pt(8);p.paragraph_format.keep_with_next=False
    for r in p.runs:
        r.font.name='Calibri';r.font.color.rgb=RGBColor(0,0,0)
        r.font.size=None
    if p._p.xpath('.//w:drawing'):
        p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.keep_with_next=True
        p.paragraph_format.space_after=Pt(2)
paras[6].paragraph_format.page_break_before=True
paras[6].runs[0].font.size=Pt(22)
paras[3].paragraph_format.space_before=Pt(15);paras[3].paragraph_format.space_after=Pt(14)
paras[0].paragraph_format.space_after=Pt(10)

# Keep each inserted code command readable without inheriting heading formatting.
for par in [paras[60],paras[105],paras[115],paras[118],paras[121],manual,validation]:
    par.paragraph_format.line_spacing=1.0;par.paragraph_format.space_after=Pt(8)
    for r in par.runs:r.font.name='Consolas';r.font.size=Pt(9)

# Restore natural image aspect ratios and constrain all images to printable width.
for shape in d.inline_shapes:
    blip=shape._inline.xpath('.//a:blip')[0]
    part=d.part.related_parts[blip.get(qn('r:embed'))]
    with Image.open(BytesIO(part.blob)) as im:w,h=im.size
    width=min(shape.width.inches,6.6)
    if 'paragraph-0' in str(part.partname):width=1.05
    # The cover logo is square and was just inserted at its target size.
    if w==h and w<400:width=1.05
    shape.width=Inches(width);shape.height=Inches(width*h/w)
    shape._inline.getparent().getparent()

# Tables: consistent grid, padding, deliberate column widths and repeated headers.
usable=d.sections[0].page_width.inches-1.5
widthmap={0:[4.8,usable-4.8],1:[1.6,usable-2.3,.7],2:[1.0,2.8,usable-3.8],3:[.9,usable-.9],4:[1.15,.8,usable-1.95],5:[1.35,usable-1.35],6:[1.35,usable-1.35],7:[.9,2.7,usable-3.6],8:[1.5,usable-1.5],9:[1.55,3.0,usable-4.55],10:[1.05,1.7,1.4,usable-4.15],11:[.85,.95,usable-1.8],12:[1.5,usable-1.5]}
for ti,t in enumerate(d.tables):
    widths=widthmap[ti];t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    # Remove inherited table styles, explicit row spacing and fixed row heights.
    t.style=None
    pr=t._tbl.tblPr
    for e in list(pr):
        if e.tag in (qn('w:tblBorders'),qn('w:tblCellSpacing')):pr.remove(e)
    for col,w in zip(t.columns,widths):col.width=Inches(w)
    for ri,row in enumerate(t.rows):
        rp=row._tr.get_or_add_trPr()
        for e in list(rp):
            if e.tag in (qn('w:trHeight'),qn('w:tblHeader')):rp.remove(e)
        if ri==0:
            e=OxmlElement('w:tblHeader');rp.append(e)
        e=OxmlElement('w:cantSplit');rp.append(e)
        for ci,c in enumerate(row.cells):
            c.width=Inches(widths[ci]);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            cp=c._tc.get_or_add_tcPr()
            for e in list(cp):
                if e.tag in (qn('w:tcBorders'),qn('w:shd'),qn('w:tcMar')):cp.remove(e)
            border=OxmlElement('w:tcBorders')
            for side in ('top','left','bottom','right'):
                e=OxmlElement('w:'+side);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'5');e.set(qn('w:color'),'D9D9D9');border.append(e)
            cp.append(border)
            shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'233E54' if ri==0 else ('F1F4F7' if ri%2 else 'FFFFFF'));cp.append(shade)
            margin=OxmlElement('w:tcMar')
            for side,num in [('top',75),('bottom',75),('left',90),('right',90)]:
                e=OxmlElement('w:'+side);e.set(qn('w:w'),str(num));e.set(qn('w:type'),'dxa');margin.append(e)
            cp.append(margin)
            for p in c.paragraphs:
                p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(1)
                p.paragraph_format.line_spacing=1.03;p.paragraph_format.keep_with_next=False
                p.paragraph_format.left_indent=Pt(0);p.paragraph_format.first_line_indent=Pt(0)
                if (ti==0 and ci==1) or (ti==4 and ci==1) or (ti==1 and ci==2):p.alignment=WD_ALIGN_PARAGRAPH.CENTER
                for r in p.runs:
                    r.font.name='Consolas' if ti==11 and ri>0 and ci==2 else 'Calibri'
                    r.font.size=Pt(9 if ti==11 and ci==2 else 10)
                    r.bold=ri==0;r.font.color.rgb=RGBColor(255,255,255) if ri==0 else RGBColor(0,0,0)

# Remove decorative paragraph borders and update fields when opened in Word.
for root in (d.element,d.styles.element):
    for e in list(root.iter(qn('w:pBdr'))):remove(e)
update=OxmlElement('w:updateFields');update.set(qn('w:val'),'true');d.settings.element.append(update)
d.core_properties.title='Multi Protocol Production and Inspection Network'
d.core_properties.subject='Milestone 1 technical report with verified evidence'
d.core_properties.author='Team 13'
d.save(DEST)
print(DEST)
