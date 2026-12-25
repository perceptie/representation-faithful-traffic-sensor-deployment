"""Build the figures in manuscript order, using the frozen Python, TeX and Cycles sources."""
from render import SRC, run, publish, tex, verify_frozen
from concurrent.futures import ThreadPoolExecutor
import sys, tempfile, argparse, shutil, os, json
from pathlib import Path
journal='TA'
spec={'1': ('01', 'fig01_site.pdf'), '2': ('02', 'fig02_amsterdam.pdf'), '3': ('03', 'fig03_contraction.pdf'), '4': ('04', 'fig04_separation.pdf'), '5': ('05', 'fig05_reductions.pdf'), '6': ('06', 'fig06_costs.pdf'), '7': ('08', 'fig07_repairs.pdf'), '8': ('09', 'fig08_limits.pdf'), '9': ('10', 'fig09_readings.pdf'), '10': ('11', 'fig10_computation.pdf'), 'S1': ('07', 'figS1_budgets.pdf')}
preamble='\\documentclass[]{interact}\\def\\RoadStudy{1}'
def vector(n,target,trace):
    no=spec[n][0]
    src=SRC/journal
    with tempfile.TemporaryDirectory(prefix='drawing-') as path:
        wd=Path(path)
        for folder in ['data','layer']:
            if (src/folder).is_dir():shutil.copytree(src/folder,wd/folder)
        for f in [SRC/'plate.tex',src/'style.tex']:shutil.copyfile(f,wd/f.name)
        start=preamble
        for f in [SRC/'interact.cls',src/('Fig'+no+'.tex')]:shutil.copyfile(f,wd/f.name)
        task=[src/('data'+no+'.py')] if no in ('02','08') else [src/'figures.py',no]
        run([sys.executable,'-B',*task],wd,{'PROJ_NETWORK':'OFF'})
        if no!='02':start+=r'\def\SearchPlot{1}'
        start+=r'\def\PlateFile{Fig'+no+'.tex}'
        (wd/'print.tex').write_text(start+r'\input{plate}'+'\n')
        build=tex(wd,'print',2)
        publish(build,target)
        if trace:
            dst=trace/target.stem;dst.mkdir()
            for f in wd.iterdir():
                if f.is_file() and f.suffix in {'.tex','.dat','.json','.log','.txt'}:shutil.copyfile(f,dst/f.name)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path,help='An empty or new directory outside the source tree')
    p.add_argument('--fig',nargs='+',choices=spec,help='Figure numbers in the current manuscript')
    p.add_argument('--trace',action='store_true',help='Save generated TeX, data and plot coordinates')
    args=p.parse_args()
    verify_frozen()
    target=args.out.resolve()
    if target.is_relative_to(SRC) or (target.exists() and any(target.iterdir())):p.error('Choose an empty output directory outside the source tree')
    target.mkdir(parents=True,exist_ok=True)
    trace=target/'trace' if args.trace else None
    if trace:trace.mkdir()
    requested=list(dict.fromkeys(args.fig or spec))
    def one(n):
        no,file=spec[n];pdf=target/file
        vector(n,pdf,trace)
    with ThreadPoolExecutor(4) as ex:list(ex.map(one,requested))
if __name__=='__main__':main()
