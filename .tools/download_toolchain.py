import concurrent.futures,hashlib,pathlib,requests,threading,time
url='https://github.com/ivankravets/pioreg-ci-mirror/releases/download/toolchain-xtensa-esp-elf-windows_amd64/6c7081f-toolchain-xtensa-esp-elf-windows_amd64-14.2.0+20241119.tar.gz'
size=380779175
out=pathlib.Path('.tools/toolchain-download.tar.gz')
with requests.get(url,headers={'Range':'bytes=0-0'},stream=True,timeout=(15,30)) as r:
 r.raise_for_status(); direct=r.url
chunk=4*1024*1024
lock=threading.Lock(); started=time.monotonic()
with out.open('wb') as f:f.truncate(size)
def fetch(start):
 end=min(size-1,start+chunk-1)
 for attempt in range(4):
  try:
   with requests.get(url+f'?chunk={start}',headers={'Range':f'bytes={start}-{end}'},timeout=(15,60)) as r:
    r.raise_for_status()
    if r.status_code!=206 or r.headers.get('Content-Range')!=f'bytes {start}-{end}/{size}':raise ValueError('Unexpected range response')
    data=r.content
    if len(data)!=end-start+1:raise ValueError('Short range')
   with lock:
    with out.open('r+b') as f:f.seek(start);f.write(data)
   return len(data)
  except Exception as exc:
   print(f'Range {start} retry {attempt+1}: {type(exc).__name__}',flush=True)
   if attempt==3:raise
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
 total=0;last=0
 for result in concurrent.futures.as_completed([pool.submit(fetch,s) for s in range(0,size,chunk)]):
  total+=result.result()
  if total-last>=32*1024*1024:
   print(f'{total/size:.0%} downloaded ({time.monotonic()-started:.0f}s)',flush=True);last=total
checksum=hashlib.sha256(out.read_bytes()).hexdigest()
assert checksum=='dddea32ed58c5dc8340a160baf454b99b350003bace3512df5d681d660c7b78f',checksum
print('VERIFIED',checksum,flush=True)
