"""Hosted metadata-only lease handoff; no publisher import or initialization."""
import hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
import hosted_identity as identity
SOURCE='ford253'
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def child(path,expected):
 raw=path.read_bytes()
 identity.import_admission_context(SOURCE,raw,expected)
 identity.verify_admission(SOURCE)
 result={'input_sha256':expected,'lease':identity._ADMISSION_LEASE,
         'polling_state':identity.export_polling_state(),'control_metrics':identity.control_metrics()}
 sys.stdout.buffer.write(canonical(result)+b'\n')
def parent():
 report={'classification':'metadata_only_exclusive_lease_handoff','publisher_requests':0,'source_initializations':0}
 try:
  identity.verify_authority(SOURCE)
  packet=identity.export_admission_context(SOURCE);raw=canonical(packet);digest=hashlib.sha256(raw).hexdigest()
  with tempfile.TemporaryDirectory(prefix='admission-lease-proof-') as td:
   path=Path(td)/'parent.json'
   with path.open('xb') as stream:stream.write(raw)
   result=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'child',str(path),digest],capture_output=True,timeout=60,check=False)
   identity.require(result.returncode==0 and not result.stderr,'Metadata lease child failed')
   receipt=json.loads(result.stdout)
   identity.require(result.stdout==canonical(receipt)+b'\n' and receipt['input_sha256']==digest
                    and receipt['lease']==packet['lease'],'Metadata lease child changed admitted context')
   identity.import_polling_state(receipt['polling_state'])
   identity.verify_admission(SOURCE)
   identity.require(receipt['control_metrics']['requests']==0,'Metadata child performed remote admission')
   report['child_control_metrics']=receipt['control_metrics'];report['child_lease_unchanged']=True
   report['lease_seconds']=300
   report['remaining_wall_seconds']=packet['lease']['expires_wall']-time.time()
   report['remaining_monotonic_seconds']=packet['lease']['expires_mono']-time.monotonic()
   report['polling_max_retained']=identity.export_polling_state()==receipt['polling_state']
 except identity.IdentityFailure as failure:report['error']={'reason':failure.reason,'fields':failure.fields}
 except Exception as failure:report['error']={'error_type':type(failure).__name__}
 report['authority_phase']=identity.AUTHORITY_PHASE;report['parent_control_metrics']=identity.control_metrics()
 (Path(os.environ['RUNNER_TEMP'])/'ford-lease-proof.json').write_bytes(canonical(report))
 print(json.dumps(report,sort_keys=True))
 if report.get('error'):raise SystemExit(1)
if __name__=='__main__':
 if len(sys.argv)==4 and sys.argv[1]=='child':child(Path(sys.argv[2]),sys.argv[3])
 elif len(sys.argv)==1:parent()
 else:raise SystemExit('Unexpected lease proof arguments')
