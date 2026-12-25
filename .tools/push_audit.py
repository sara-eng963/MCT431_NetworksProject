import re, subprocess
from pathlib import Path
names=subprocess.check_output(['git','diff','--cached','--name-only','--diff-filter=ACMR'],text=True).splitlines()
bad=[]
pattern=re.compile(rb'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----|"(?:password|ssid)"\s*:\s*"[^"\r\n]+"')
for name in names:
    assert not name.startswith(('.tools/','.venv/','output/')),name
    assert Path(name).suffix.lower() not in ('.pdf','.docx'),name
    blob=subprocess.check_output(['git','show',':'+name])
    if pattern.search(blob):bad.append(name)
print('Staged files:',len(names),'Credential pattern matches:',bad,'Reports staged: 0')
assert not bad
# Normalize generated SVG whitespace only; raw evidence is left unchanged.
for name in names:
    if name.startswith('docs/evidence/') and name.endswith('.svg'):
        path=Path(name)
        path.write_text('\n'.join(x.rstrip() for x in path.read_text(encoding='utf-8').splitlines())+'\n',encoding='utf-8')
