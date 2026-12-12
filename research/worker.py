"""Trusted subprocess entrypoint. No hidden data or model credentials are provided."""
import importlib.util
import json
import sys
from pathlib import Path


if __name__ == '__main__':
    solver, inp, out = map(Path, sys.argv[1:])
    sys.path.insert(0, str(solver.parent))
    spec = importlib.util.spec_from_file_location('candidate_solver', solver)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.solve(json.loads(inp.read_text(encoding='utf-8')))
    out.write_text(json.dumps(result), encoding='utf-8')
