import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluation.run_bundle import run
from research.common import sha, write


class EvaluatorInterfaceChecks(unittest.TestCase):
    def bundle(self, root):
        bundle = root/'bundle'; frozen = bundle/'B0'
        (frozen/'methods/main').mkdir(parents=True)
        (frozen/'methods/main/solver.py').write_text('def solve(data): return {}')
        (frozen/'methods/main/gc_lib.py').write_text('# helper')
        write(frozen/'manifest.json', {p.relative_to(frozen).as_posix():sha(p)
                                      for p in frozen.rglob('*') if p.is_file()})
        write(bundle/'bundle.json', {'hidden_evaluation_allowed':False,
              'entries':[{'name':'B0','frozen_manifest_sha256':sha(frozen/'manifest.json')}]})
        return bundle

    def test_fixture_bundle_is_rejected_before_hidden_docker_launch(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); bundle=self.bundle(root)
            with patch('evaluation.run_bundle.subprocess.run') as docker, self.assertRaises(ValueError):
                run(bundle,root/'private-task',root/'results')
            docker.assert_not_called()
            self.assertFalse((root/'results').exists())

    def test_public_interface_uses_readonly_methods_offline_and_fixed_resources(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);bundle=self.bundle(root)
            with patch('evaluation.run_bundle.subprocess.run',return_value=subprocess.CompletedProcess([],0,'public-check','')) as docker:
                run(bundle,root/'task',root/'results',public_only=True)
            self.assertEqual(docker.call_count,2)
            cmd=docker.call_args_list[1].args[0]
            self.assertEqual(cmd[cmd.index('--network')+1],'none')
            self.assertEqual(cmd[cmd.index('--cpus')+1],'2')
            self.assertEqual(cmd[cmd.index('--memory')+1],'12g')
            self.assertTrue(any('dst=/app/methods,readonly' in x for x in cmd))
            self.assertEqual(cmd[-3:],['python','-u','/app/selfcheck.py'])


if __name__=='__main__':unittest.main()
