"""Metadata-only hosted diagnosis. Never grants authority or imports a publisher."""
import hashlib,json,os
from pathlib import Path
import original_identity as identity

EXPECTED_HEAD = '5340e7079c0deda4a6ad8acf0798f85e8c3a4bb8'
RUN = 47571348634
PHASES = (
 ('original-run',identity.REPOSITORY,f'/actions/runs/{RUN}'),
 ('original-branch-history',identity.REPOSITORY,'/actions/runs?branch=qa%2Fford-admission-recovery-253-dec05&event=push&per_page=2'),
 ('original-job',identity.REPOSITORY,f'/actions/runs/{RUN}/attempts/1/jobs?per_page=10'),
 ('pipeline-main',identity.PIPELINE,'/git/ref/heads/main'),
 ('retired-original-workflow',identity.REPOSITORY,'/actions/workflows/442403913'),
 ('workspace-inventory',identity.REPOSITORY,'/actions/workflows?per_page=100&page=1'),
 ('pipeline-inventory',identity.PIPELINE,'/actions/workflows?per_page=100&page=1'),
 ('conditional-original-run',identity.REPOSITORY,f'/actions/runs/{RUN}'),
)

def main():
 if 'DATA_SOURCE_TOKEN' in os.environ:raise RuntimeError('Publication credential forbidden')
 report={'classification':'metadata_only_diagnostic_no_collection_authority','original_head':EXPECTED_HEAD,'original_run':RUN,'phases':[],'publisher_requests':0}
 for phase,repository,path in PHASES:
  row={'phase':phase};before=identity.control_metrics()
  try:
   data=identity.control_json(repository,path)
   row['result']='parsed_closed'
   if phase in ('original-run','conditional-original-run'):
    identity.require(data.get('id')==RUN and data.get('head_sha')==EXPECTED_HEAD,'Original diagnostic run identity changed')
    row.update(status=identity.display(data.get('status')),conclusion=identity.display(data.get('conclusion')))
   elif phase=='pipeline-main':row['expected_main_match']=data.get('object',{}).get('sha')==identity.PIPELINE_SHA
   elif phase=='retired-original-workflow':row['state']=identity.display(data.get('state'))
   elif 'inventory' in phase or 'history' in phase:row['total_count']=data.get('total_count')
  except identity.IdentityFailure as error:
   row.update(result='controlled_failure',reason=error.reason,fields=error.fields)
  except Exception as error:
   row.update(result='unclassified_failure',error_type=type(error).__name__)
  row['before']=before;row['after']=identity.control_metrics();report['phases'].append(row)
  if row['result']!='parsed_closed':break
 report['control_metrics']=identity.control_metrics()
 output=Path(os.environ['RUNNER_TEMP'])/'control-diagnostic.json'
 output.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print(json.dumps(report,sort_keys=True))
 if any(p['result']!='parsed_closed' for p in report['phases']):raise SystemExit(1)

if __name__=='__main__':main()
