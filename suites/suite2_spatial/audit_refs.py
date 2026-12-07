import time
import checks as c,run_matrix as m
start=time.monotonic()
p=c.structure()
p['wall_seconds']=time.monotonic()-start
m.save(c.D/'pscc_five_cities_v4.json',p)
start=time.monotonic()
f=c.finite()
f['reference_rerun_wall_seconds']=time.monotonic()-start
m.save(m.HERE/'tmp/finite_reference.json',f)
