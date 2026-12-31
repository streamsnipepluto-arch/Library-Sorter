"""Time synthetic project discovery and policy evaluation in a temporary workspace."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import development_audit
import project_dashboard as dashboard
import project_registry as registry
import recovery_optimization
import recovery_policies as policies
import recovery_remediation


def benchmark(size=1200):
    def measure(label,fn,*args):
        start = perf_counter()
        result = fn(*args)
        print(f'{label}: {perf_counter()-start:.3f}s',flush=True)
        return result

    with TemporaryDirectory(dir=Path.home() if os.name=='nt' else None) as tmp:
        workspace = Path(tmp).resolve()/'work'
        app = workspace.parent/'settings'
        app.mkdir()
        paths = [workspace/f'demo-{i:05}' for i in range(size)]
        for path in paths:
            path.mkdir(parents=True)
            (path/'requirements.txt').touch()
            (path/'app.py').write_text('# demo')
        result = measure('Discovery + intelligence',dashboard.build,workspace,dashboard.Options(intelligence=True))
        if {e.project.path for e in result.entries}!=set(paths):
            raise RuntimeError('Incomplete discovery')
        registry.register(app,workspace)
        for label in ('First refresh','Unchanged refresh'):
            measure(label,registry.refresh,app)
            if len(registry.records(app))!=size:
                raise RuntimeError('Incomplete registry')
        policies.save(app,policies.load(app),sources=list(map(str,paths)),assign='Experimental',approved=True)
        plans = measure('Policy plans',recovery_remediation.scan,app)
        if len(plans)!=size:
            raise RuntimeError('Incomplete plans')
        measure('Optimization',recovery_optimization.scan,app)
        stores = measure('Store inspection',development_audit.inspect,app)
        if any(s.status=='Review' for s in stores) or stores[0].count!=size:
            raise RuntimeError(stores)
        print(size,'projects checked')


if __name__=='__main__':
    benchmark()
