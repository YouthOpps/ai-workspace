"""One-shot hosted observer of the unchanged original Cloudflare native test."""
import base64,contextlib,copy,gzip,hashlib,importlib.util,io,json,os,pathlib,runpy,subprocess,sys,time,urllib.error,urllib.parse
ROOT=pathlib.Path('data-pipeline/adapters/cloudflare')
HERE=pathlib.Path(__file__).resolve().parent
CAPTURE={'requests':[],'persistence':[],'observer_errors':[],'fetches':[],'catalogues':[],'purpose':[],'classifications':[],'original_outcome':None,'checks':{}}

def native():
 assert os.environ.get('GITHUB_ACTIONS')=='true'
 assert 'DATA_SOURCE_TOKEN' not in os.environ
 scope=json.loads((HERE/'scope.json').read_text())
 for name,digest in scope['source_files'].items():
  assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest
 assert subprocess.check_output(['git','-C','data-pipeline','rev-parse','HEAD'],text=True).strip()==scope['pipeline_sha']
 assert subprocess.check_output(['git','-C','website','rev-parse','HEAD'],text=True).strip()==scope['website_sha']
 CAPTURE['scope']=scope
 CAPTURE['identity']={k:os.environ.get(k) for k in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_REF','GITHUB_JOB')}
 spec=importlib.util.spec_from_file_location('adapter',ROOT/'adapter.py');m=importlib.util.module_from_spec(spec);sys.modules['adapter']=m;spec.loader.exec_module(m)
 orig_open,orig_save,orig_fetch,orig_catalog=m._OPENER.open,m.Journal.save,m.fetch_source,m.collect_catalog
 def observe_response(response,entry):
  entry['status']=response.status;entry['response_headers']=list(response.headers.items())
  read,close=response.read,response.close
  def observed_read(*args,**kwargs):
   try:segment=read(*args,**kwargs)
   except BaseException as error:
    partial=getattr(error,'partial',b'')
    if isinstance(partial,bytes):entry['segments'].append(partial)
    entry['read_error']=type(error).__name__;raise
   entry['segments'].append(segment);return segment
  def observed_close(*args,**kwargs):
   try:return close(*args,**kwargs)
   finally:
    if entry['completion'] is None:
     entry['completion']=time.monotonic();entry['wall_completion']=time.time()
  response.read,response.close=observed_read,observed_close
 def observed_open(request,*args,**kwargs):
  if urllib.parse.urlsplit(request.full_url).hostname!=m.HOST:return orig_open(request,*args,**kwargs)
  entry={'url':request.full_url,'request_headers':dict(request.header_items()),'purpose':copy.deepcopy(CAPTURE['purpose'][-1]),'start':time.monotonic(),'wall_start':time.time(),'completion':None,'segments':[],'quiet_until':m._QUIET_UNTIL}
  CAPTURE['requests'].append(entry)
  try:response=orig_open(request,*args,**kwargs)
  except urllib.error.HTTPError as error:observe_response(error,entry);raise
  except BaseException as error:
   entry.update(completion=time.monotonic(),wall_completion=time.time(),error=type(error).__name__);raise
  observe_response(response,entry);return response
 def observed_save(journal):
  event={'before':copy.deepcopy(journal.state),'monotonic':time.monotonic()};CAPTURE['persistence'].append(event)
  try:result=orig_save(journal)
  except BaseException as error:event['error']=type(error).__name__;raise
  finally:
   event['after']=copy.deepcopy(journal.state)
   try:event['journal']=os.pread(journal.fd,m.MAX_STATE_BYTES+1,0)
   except BaseException as error:CAPTURE['observer_errors'].append('journal observer: '+type(error).__name__)
  return result
 def observed_fetch(url,*args,**kwargs):
  CAPTURE['purpose'].append({'url':url,'inventory':kwargs.get('inventory',False),'robots':kwargs.get('robots',False)})
  try:
   result=orig_fetch(url,*args,**kwargs);CAPTURE['fetches'].append({'url':url,'text':result,'purpose':copy.deepcopy(CAPTURE['purpose'][-1])});return result
  finally:CAPTURE['purpose'].pop()
 def observed_catalog():
  result=orig_catalog();CAPTURE['catalogues'].append(copy.deepcopy(result));return result
 m._OPENER.open,m.Journal.save,m.fetch_source,m.collect_catalog=observed_open,observed_save,observed_fetch,observed_catalog
 orig_parse=m.parse_inventory_record
 def observed_parse(item):
  result=orig_parse(item)
  CAPTURE['classifications'].append({'round':len(CAPTURE['catalogues']),'item':copy.deepcopy(item),'record':copy.deepcopy(result[0]),'reason':result[1]})
  return result
 m.parse_inventory_record=observed_parse
 stdout,stderr=io.StringIO(),io.StringIO()
 with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
  try:runpy.run_path(str(ROOT/'test_adapter.py'),run_name='__main__')
  except SystemExit as error:CAPTURE['original_outcome']=error.code
  except BaseException as error:CAPTURE['original_outcome']=type(error).__name__;CAPTURE['original_exception']=str(error)
  else:CAPTURE['original_outcome']=0
 CAPTURE['original_stdout'],CAPTURE['original_stderr']=stdout.getvalue(),stderr.getvalue()
 if CAPTURE['persistence']:
  final=CAPTURE['persistence'][-1]
  decoded=m.validate_state(json.loads(final['journal']))
  assert decoded==final['after']
  CAPTURE['final_state']=decoded
 requests=CAPTURE['requests']
 if not requests and CAPTURE['original_outcome']!=0:
  CAPTURE['checks'].update(physical_requests=0,preaccess_failure=True)
  return
 assert requests and all(r['completion'] is not None for r in requests)
 assert all({k.lower():v for k,v in r['request_headers'].items()}['user-agent']==m.USER_AGENT for r in requests)
 gaps=[b['start']-a['completion'] for a,b in zip(requests,requests[1:])]
 maximum=max(sum(p['start']-60<r['start']<=p['start'] for r in requests) for p in requests)
 inv=[r for r in requests if r['purpose']['inventory']];pagegaps=[b['start']-a['completion'] for a,b in zip(inv,inv[1:])]
 assert all(g>=12.2 for g in gaps) and maximum<=5 and all(g>=30 for g in pagegaps)
 CAPTURE['checks'].update(minimum_physical_completion_gap=min(gaps,default=None),maximum_starts_rolling60=maximum,minimum_inventory_completion_gap=min(pagegaps,default=None),physical_requests=len(requests))
 if len(CAPTURE['catalogues'])==2:
  cards,totals=CAPTURE['catalogues'][0]
  closing,closing_totals=CAPTURE['catalogues'][1]
  first=[x for x in CAPTURE['classifications'] if x['round']==1]
  second=[x for x in CAPTURE['classifications'] if x['round']==2]
  assert {str(x['item']['id']) for x in first}==set(cards) and len(first)==len(cards)
  assert {str(x['item']['id']) for x in second}==set(closing) and len(second)==len(closing)
  m.parse_inventory_record=orig_parse
  assert m.admitted_snapshot(cards)[2]==m.admitted_snapshot(closing)[2]
  CAPTURE['checks'].update(complete_inventory_reconciled=True,inventory_totals=totals,closing_inventory_totals=closing_totals,global_unique_candidates=len(cards),global_ids_added=len(set(closing)-set(cards)),global_ids_removed=len(set(cards)-set(closing)),included_us_opportunities=sum(x['record'] is not None for x in first))
 if CAPTURE['original_outcome']!=0:return
 records=json.loads(stdout.getvalue());m.validate_records(records)
 assert CAPTURE['checks'].get('complete_inventory_reconciled')
 temporal={'created_at','first_seen_at','updated_at','last_seen_at','last_checked_at'}
 material=lambda rows:{r['id']:{k:v for k,v in r.items() if k not in temporal} for r in rows}
 fetched={r['url']:r['text'] for r in CAPTURE['fetches']}
 replay=[orig_parse(c)[0] for c in cards.values()];replay=[r for r in replay if r is not None]
 assert material(replay)==material(records)
 stamp=m.utc_now();filtered=m.remove_expired_records(records,stamp);results={}
 for case,rows in [('raw',records),('filtered',filtered),('derived_valid_empty',[])]:
  m.validate_records(rows,allow_empty=not rows)
  result=subprocess.run(['node',str(HERE/'consumer.mjs')],input=json.dumps({'records':rows,'metadata':m.metadata(stamp,{},rows)}),text=True,capture_output=True,timeout=30)
  assert result.returncode==0,result.stderr[-500:]
  results[case]=json.loads(result.stdout)
 CAPTURE['checks'].update(consumer=results,expired_actual_count=len(records)-len(filtered),complete_captured_replay=True)

def main():
 try:native()
 except BaseException as error:CAPTURE['observer_errors'].append(type(error).__name__+': '+str(error))
 finally:
  output=pathlib.Path(os.environ['RUNNER_TEMP'])/'cloudflare-native-evidence';output.mkdir(mode=0o700)
  raw=json.dumps(CAPTURE,default=lambda value:{'bytes_base64':base64.b64encode(value).decode()} if isinstance(value,bytes) else sorted(value) if isinstance(value,set) else str(value),sort_keys=True).encode()
  encrypted=subprocess.run(['openssl','cms','-encrypt','-binary','-aes-256-cbc','-outform','DER',str(HERE/'reviewer.pem')],input=gzip.compress(raw),capture_output=True,check=True).stdout
  (output/'capture.cms').write_bytes(encrypted)
  public={'original_outcome':CAPTURE['original_outcome'],'observer_errors':CAPTURE['observer_errors'],'checks':CAPTURE['checks'],'capture_sha256':hashlib.sha256(encrypted).hexdigest(),'publisher_requests':len(CAPTURE['requests']),'production':False}
  (output/'outcome.json').write_text(json.dumps(public,indent=2))
  print(json.dumps(public))
 return 0 if CAPTURE['original_outcome']==0 and not CAPTURE['observer_errors'] else 1

if __name__=='__main__':sys.exit(main())
