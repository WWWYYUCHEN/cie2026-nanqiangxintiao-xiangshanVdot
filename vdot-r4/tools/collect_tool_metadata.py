"""Collect static tool paths and hashes. Never invoke any of the inventoried executables."""
import argparse,json,shutil
from pathlib import Path
from repro_common import need,sha,save,now

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('inventory','tool-paths','firtool','mill-assembly','verilator-root'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--verilator',type=Path);a=p.parse_args()
    need(not a.inventory.exists() and not a.tool_paths.exists(),'NEW_METADATA_RECEIPTS_REQUIRED')
    tools={}
    for name in ('python3','git','java','javac','make','clang-14','clang++-14','gcc-11','g++-11','ar','ld','perl','autoconf','flex','bison','verilator'):
        path=str(a.verilator) if name=='verilator' and a.verilator else shutil.which(name)
        tools[name]=dict(present=bool(path),path=path,sha256=sha(path) if path and Path(path).is_file() else None)
    files=[]
    for path in (a.firtool,a.mill_assembly,a.verilator_root/'include/verilated.mk'):
        need(path.is_file(),'EXPLICIT_TOOL_FILE_MISSING:'+str(path));files.append(dict(path=str(path.absolute()),bytes=path.stat().st_size,sha256=sha(path)))
    save(a.inventory,dict(at_utc8=now(),tools=tools,installed_package_metadata=[],native_tools_executed=False))
    save(a.tool_paths,dict(files=files,native_tools_executed=False))
    print(json.dumps(dict(status='STATIC_TOOL_PATHS_HASHED',native_tools_executed=False,tools_present=sum(r['present'] for r in tools.values()))))

if __name__=='__main__':main()
