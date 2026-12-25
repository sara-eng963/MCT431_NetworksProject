from pathlib import Path
import sys,json,csv,struct,binascii
from docx import Document
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Gateway'))
from protocol import decode_atr,EVENT
from inspection_protocol import CONFIGURE,JOB,REPLY,STATUS,HEARTBEAT,RESET
source=Path('C:/Users/aliwa/OneDrive/Desktop/Networks/MCT431 Technical Report Updated.docx')
d=Document(source)
print('Sections',len(d.sections),'tables',len(d.tables),'images',len(d.inline_shapes))
print('Image inches',[(round(s.width.inches,2),round(s.height.inches,2)) for s in d.inline_shapes])
print('Margins',[(s.top_margin.inches,s.bottom_margin.inches,s.left_margin.inches,s.right_margin.inches) for s in d.sections])
folder=ROOT/'logs/milestone1-20261118'
checks={}
results=json.loads((folder/'acceptance-final/results.json').read_text())
checks['six_cases_pass']=len(results['results'])==6 and all(r['passed'] for r in results['results'])
samples=list(csv.DictReader((folder/'acceptance-final/status.csv').open(newline='')))
checks['sampled_case_peaks']={case:max(int(r['waiting']) for r in samples if r['case']==case) for case in set(r['case'] for r in samples)}
for batch in ('3319905393','2436490721'):
    matches=list((ROOT/'logs').rglob(f'batch-{batch}.csv'))
    checks['batch_'+batch]=[]
    for path in matches:
        rows=list(csv.DictReader(path.open(newline='')))
        checks['batch_'+batch].append({'file':str(path.relative_to(ROOT)),'rows':len(rows),'pass':sum(r['verdict']=='PASS' for r in rows),'fail':sum(r['verdict']=='FAIL' for r in rows)})
hex_checks=[]
serial=[json.loads(line) for line in (folder/'serial-1794984534484209000.jsonl').read_text().splitlines()]
for row in d.tables[11].rows[1:]:
    seq,phase,hexvalue=[c.text for c in row.cells]
    raw=bytes.fromhex(hexvalue);test,actual_seq,payload=decode_atr(raw)
    msg=EVENT.unpack(payload)
    hex_checks.append({'sequence':actual_seq,'valid_crc':True,'test_id':test,'payload_len':len(payload),'fields':msg,'present_in_serial_file':any(hexvalue in str(x) for x in serial)})
checks['hex_examples']=hex_checks
requests={};completions={}
for line in (folder/'inspector-serial.jsonl').read_text().splitlines():
    item=json.loads(line)
    if item.get('event')=='inspection_request':requests[item['job_id']]=item
    if item.get('event')=='inspection_completed':completions[item['job_id']]=item
checks['serial_counts']={'requests':len(requests),'completions':len(completions),'all_matched':all(requests[k]['part_id']==v['part_id'] for k,v in completions.items())}
checks['job235']={'request':requests.get(235),'completion':completions.get(235)}
def packets(path):
    raw=path.read_bytes();i=0;out=[]
    while i<len(raw):
        kind,size=struct.unpack_from('<II',raw,i)
        if kind==6:
            cap=struct.unpack_from('<I',raw,i+20)[0];out.append(raw[i+28:i+28+cap])
        i+=size
    return out
orig=packets(folder/'capture-final/milestone1.pcapng');annotated=packets(folder/'capture-final/milestone1-annotated.pcapng')
checks['packet_count']=len(orig);checks['annotation_preserves_packets']=orig==annotated
index=list(csv.DictReader((folder/'capture-final/packet-index.csv').open(encoding='utf-8',newline='')))
checks['packet_example']=[r for r in index if r['frame_number'] in ('101','102')]
checks['message_sizes']={name:obj.size for name,obj in [('configure',CONFIGURE),('inspect',JOB),('reply',REPLY),('status',STATUS),('heartbeat',HEARTBEAT),('reset',RESET)]}
(ROOT/'.tools/report-work/fact_check_results.json').write_text(json.dumps(checks,indent=2)+'\n',encoding='utf-8')
print(json.dumps(checks,indent=2).encode('ascii','replace').decode())
