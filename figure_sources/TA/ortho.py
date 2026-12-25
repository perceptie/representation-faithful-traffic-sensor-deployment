"""Lossless placement of archived PDOK JPEG streams, using opaque PDF color mapping."""
from pathlib import Path
import hashlib,json
def photo(name,width,weight,white=0.):
    m=json.loads(Path('layer/manifest.json').read_text())[name]
    f=Path('layer',name+'.jpg')
    assert hashlib.sha256(f.read_bytes()).hexdigest()==m['sha256']
    assert 0<=white<1 and 0<=weight<1
    ends=[]
    # Resolve the original navy screen, then the white hull tint on panel d.
    for val in (24,44,76):
        for sample in (0,1):
            c=(1-white)*((1-weight)*sample+weight*val/255.)+white
            ends.append('%.9f'%c)
    return r'\orthoRGB{%.8f}{%s}{%s}'%(width,f.as_posix(),' '.join(ends))
