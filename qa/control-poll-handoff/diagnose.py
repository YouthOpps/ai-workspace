"""Two GitHub metadata reads with real subprocess MAX polling custody."""
import hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
import hosted_identity as identity

PATH = '/git/ref/heads/main'

def canonical(value):
 return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def once(path,value):
 raw=canonical(value)
 with path.open('xb') as stream:stream.write(raw)
 return hashlib.sha256(raw).hexdigest()

def read_handoff(path, expected):
 raw=path.read_bytes()
 identity.require(hashlib.sha256(raw).hexdigest()==expected,'Polling handoff bytes changed')
 return json.loads(raw)

def child(incoming,outgoing,expected):
 state=read_handoff(incoming,expected)
 identity.import_polling_state(state)
 before=time.monotonic();error=None
 try:
  result=identity.control_json(identity.PIPELINE,PATH)
  identity.require(result['object']['sha']==identity.PIPELINE_SHA,'Producer revision differs during metadata diagnostic')
 except identity.IdentityFailure as failure:error={'reason':failure.reason,'fields':failure.fields}
 except Exception as failure:error={'error_type':type(failure).__name__}
 finally:
  receipt_digest=once(outgoing,{'input_sha256':expected,'polling_state':identity.export_polling_state(),
                 'control_metrics':identity.control_metrics(),'elapsed_seconds':time.monotonic()-before,'error':error})
  sys.stdout.write(receipt_digest+'\n')
 if error:raise SystemExit(1)

def parent():
 identity.require('DATA_SOURCE_TOKEN' not in os.environ,'Publication credential forbidden')
 report={'classification':'metadata_only_poll_handoff_no_collection_authority','publisher_requests':0}
 try:
  first=identity.control_json(identity.PIPELINE,PATH)
  identity.require(first['object']['sha']==identity.PIPELINE_SHA,'Producer revision differs during metadata diagnostic')
  before=identity.export_polling_state();report['parent_before']=identity.control_metrics()
  with tempfile.TemporaryDirectory(prefix='control-poll-handoff-') as directory:
   incoming=Path(directory)/'parent.json';outgoing=Path(directory)/'child.json';once(incoming,before)
   expected_input=hashlib.sha256(canonical(before)).hexdigest()
   start=time.monotonic()
   result=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'child',str(incoming),str(outgoing),expected_input],capture_output=True,timeout=240,check=False)
   identity.require(outgoing.is_file(),'Child polling custody receipt missing')
   identity.require(len(result.stdout)==65 and result.stdout.endswith(b'\n') and all(c in b'0123456789abcdef' for c in result.stdout[:-1]),'Child polling receipt digest missing')
   receipt=read_handoff(outgoing,result.stdout[:-1].decode('ascii'))
   identity.require(receipt['input_sha256']==expected_input,'Child polling input differs')
   identity.import_polling_state(receipt['polling_state'])
   report['child']={key:receipt[key] for key in ('control_metrics','elapsed_seconds','error')}
   report['child_exit']=result.returncode;report['total_elapsed_seconds']=time.monotonic()-start
   after=identity.export_polling_state()
   for key,wall,mono in receipt['polling_state']['endpoints']:
    match=[row for row in after['endpoints'] if row[0]==key]
    identity.require(len(match)==1 and match[0][1]>=wall and match[0][2]>=mono,'Parent lost child polling MAX')
   report['returned_max_constraints_retained']=True
   report['parent_remaining_deadlines_seconds']=[max(0,row[1]-time.time(),row[2]-time.monotonic()) for row in after['endpoints']]
   identity.require(result.returncode==0 and not result.stderr and receipt['error'] is None,'Metadata child did not finish cleanly')
 except identity.IdentityFailure as failure:report['error']={'reason':failure.reason,'fields':failure.fields}
 except Exception as failure:report['error']={'error_type':type(failure).__name__}
 report['parent_after']=identity.control_metrics()
 (Path(os.environ['RUNNER_TEMP'])/'control-poll-handoff.json').write_bytes(canonical(report))
 print(json.dumps(report,sort_keys=True))
 if report.get('error'):raise SystemExit(1)

if __name__=='__main__':
 if len(sys.argv)==5 and sys.argv[1]=='child':child(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
 elif len(sys.argv)==1:parent()
 else:raise SystemExit('Unexpected diagnostic arguments')
