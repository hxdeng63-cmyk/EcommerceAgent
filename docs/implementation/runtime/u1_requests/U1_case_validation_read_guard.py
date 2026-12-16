import pathlib,runpy,sys
blocked=pathlib.Path(sys.argv[1]).resolve()
script=sys.argv[2];sys.argv=sys.argv[2:]
def audit(event,args):
 if event=='open' and isinstance(args[0],(str,bytes)):
  p=pathlib.Path(args[0]).resolve()
  if p==blocked or blocked in p.parents: raise RuntimeError('Mutable support input read: '+str(p))
sys.addaudithook(audit)
runpy.run_path(script,run_name='__main__')
