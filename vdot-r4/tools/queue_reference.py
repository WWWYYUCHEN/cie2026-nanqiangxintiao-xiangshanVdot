"""Read-only common-reference contract for a historical or freshly source-built A/B queue."""
import hashlib,json
from pathlib import Path
from repro_common import ROOT,REFERENCE,need,sha
from check_common_reference import check

SOURCE_ARCHIVE='7e33cbf18e2cf55c484b2a142f5008f002727abca5a0637127a72143feccd866'
REFERENCE_OK='SOURCE_REFERENCE_COMPILED_RUNTIME_NOT_QUALIFIED'

def read(path):
    path=Path(path);need(path.is_file() and not path.is_symlink(),'REGULAR_REFERENCE_RECEIPT_REQUIRED:'+path.name)
    return json.loads(path.read_bytes())

def select_reference(request):
    """Do not build, load a DSO, rewrite provenance or manufacture an exit receipt."""
    mode=request.get('common_reference_mode','historical-build02')
    need(mode in ('historical-build02','new-source-build-only'),'EXPLICIT_COMMON_REFERENCE_MODE_REQUIRED')
    expected=request['common_reference_sha256']
    need(isinstance(expected,str) and len(expected)==64 and all(c in '0123456789abcdef' for c in expected),'EXACT_COMMON_REFERENCE_SHA_REQUIRED')
    if mode=='historical-build02':need(expected==REFERENCE,'HISTORICAL_QUEUE_REFERENCE_MUST_REMAIN_8FBE')
    values=request['inputs'];source=Path(values['reference_source']).resolve(strict=True);so=Path(values['reference_so']).resolve(strict=True)
    binding_path=Path(values['reference_binding']).resolve(strict=True);binding=read(binding_path)
    identity=check(source,so,binding_path)
    need(identity['mode']==mode and identity['sha256']==expected,'REQUEST_REFERENCE_IDENTITY_MISMATCH')
    contract=dict(mode=mode,sha256=expected,source_realpath=str(source),product_realpath=str(so),
        binding_sha256=identity['binding_sha256'],source_code_index_sha256=identity['source_code_index_sha256'],
        required_runtime_reference_args=['--diff',str(so)],historical_reference_sha256=REFERENCE,
        historical_performance_identity_rebound=False,new_reference_full_core_integration_qualified=False)
    if mode=='historical-build02':
        need(not request.get('reference_build_evidence'),'NEW_BUILD_EVIDENCE_CANNOT_BE_SILENTLY_ASSIGNED_TO_HISTORICAL_MODE')
        return contract
    need(request.get('reference_build_evidence') and request.get('reference_compile_receipt'),'FRESH_REFERENCE_BUILD_EVIDENCE_AND_COMPILE_REQUIRED')
    ev=Path(request['reference_build_evidence']).resolve(strict=True);compile_path=Path(request['reference_compile_receipt']).resolve(strict=True)
    need(compile_path==ev/'compile.exit.json','FRESH_REFERENCE_COMPILE_PATH_MISMATCH')
    need(binding_path==ev/'REFERENCE-BINDING.json','FRESH_REFERENCE_BINDING_PATH_MISMATCH')
    result_path=ev/'RESULT.json';product_path=ev/'PRODUCT.json';result=read(result_path);product=read(product_path)
    need(result.get('schema')=='vdot-r4-source-only-reference-build/1' and result.get('status')==REFERENCE_OK
         and result.get('native_reference_build_started') is True,'SUCCESSFUL_BUILD_REFERENCE_PRODUCER_REQUIRED')
    need(result.get('source_archive_sha256')==SOURCE_ARCHIVE,'WRONG_PUBLIC_PRUNED_REFERENCE_SOURCE')
    need(Path(result['source_root']).resolve()==source and Path(result['output']).resolve()/ 'NEMU'==source
         and Path(result['evidence']).resolve()==ev,'REFERENCE_PRODUCER_LAYOUT_MISMATCH')
    need(result['public_source_code_binding_sha256']==identity['source_code_index_sha256'],'REFERENCE_PRODUCER_CODE_LOCK_MISMATCH')
    need(identity['layout_kind']=='source-build-default' and source/'build/riscv64-nemu-interpreter-so'==so,'FRESH_REFERENCE_DEFAULT_LAYOUT_REQUIRED')
    need(product.get('mode')=='NEW_SOURCE_REFERENCE_BUILD_ONLY' and Path(product['path']).resolve()==so
         and product['sha256']==expected and product['bytes']==so.stat().st_size,'REFERENCE_PRODUCER_PRODUCT_MISMATCH')
    stages=result.get('stages',[]);need([s[0] for s in stages]==['configure','softfloat','compile'],'REFERENCE_THREE_STAGE_ORDER_REQUIRED')
    prefix=['-C',str(source),'-j1','--trace','git_commit=','CCACHE=']
    expected_argv=dict(configure=prefix+['codex_r3_defconfig'],
        softfloat=prefix+['BUILD_DIR='+str(source/'build'),'resource/softfloat/build/softfloat.a'],
        compile=prefix+['BUILD_DIR='+str(source/'build'),'app'])
    make=stages[0][1][0]
    need(Path(make).name in ('make','gmake'),'REFERENCE_MAKE_DRIVER_REQUIRED')
    stage_hashes={}
    for name,argv in stages:
        path=ev/(name+'.exit.json');row=read(path)
        need(row.get('stage')==name and row.get('state')=='SUCCEEDED' and row.get('exit')==0,'REFERENCE_STAGE_NOT_SUCCEEDED:'+name)
        need(read(ev/(name+'.argv.json'))==argv,'REFERENCE_STAGE_ARGV_MISMATCH:'+name)
        need(argv==[make,*expected_argv[name]],'REFERENCE_STAGE_NOT_BUILD_REFERENCE_COMMAND:'+name)
        need('-C' in argv and Path(argv[argv.index('-C')+1]).resolve()==source,'REFERENCE_STAGE_SOURCE_MISMATCH:'+name)
        stage_hashes[name]=sha(path)
    need(binding['source_compile_receipt_sha256']==stage_hashes['compile'],'REFERENCE_BINDING_COMPILE_SHA_MISMATCH')
    contract.update(source_archive_sha256=SOURCE_ARCHIVE,compile_receipt_path=str(compile_path),compile_receipt_sha256=stage_hashes['compile'],
        reference_build_evidence=str(ev),reference_result_sha256=sha(result_path),reference_product_receipt_sha256=sha(product_path),
        reference_stage_exit_sha256=stage_hashes,producer='build_reference.py',old_clean_build_receipts_adapted=False)
    return contract

def check_plan_reference(plan,contract):
    ref=plan['common_reference'];profile=plan['profile']
    for key in ('mode','sha256','source_realpath','product_realpath','binding_sha256','source_code_index_sha256'):
        need(ref[key]==contract[key],'ROLE_REFERENCE_DIFFERS_FROM_QUEUE:'+key)
    for key,value in dict(reference_mode=contract['mode'],reference_sha256=contract['sha256'],reference_binding_sha256=contract['binding_sha256']).items():
        need(profile[key]==value,'ROLE_REFERENCE_PROFILE_DIFFERS:'+key)
    need(hashlib.sha256(json.dumps(profile,sort_keys=True).encode()).hexdigest()==plan['effective_profile_sha256'],'ROLE_EFFECTIVE_PROFILE_INVALID')

def check_product(role,product,contract,profile_sha):
    need(product['role']==role and product['reference_sha256']==contract['sha256']
         and product['effective_profile_sha256']==profile_sha,'ROLE_OUTPUT_BINDING_CHANGED')

def queue_identity(request,profile_sha,contract):
    # Preserve historical queue fingerprints, including old request files without a mode field.
    payload=dict(inputs=request['inputs'],work=request['work'],archive_directory=str(Path(request['archive_directory'])),
        profile=profile_sha,locks=request['serialization_locks'],policy=request['resource_policy'])
    if contract['mode']=='new-source-build-only':payload['common_reference_contract']=contract
    return hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
