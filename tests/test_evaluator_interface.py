import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluation.run_bundle import run
from research.common import sha, write
from evaluation.build_comparison import combine, ARMS
from research.export import verify_manifest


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

    def real_like_bundle(self, root):
        root.mkdir()
        bundle = self.bundle(root)
        entries = [{'name':'B0','frozen_manifest_sha256':sha(bundle/'B0/manifest.json')}]
        for arm in ARMS:
            shutil.copytree(bundle/'B0', bundle/arm)
            entries.append({'name':arm,'frozen_manifest_sha256':sha(bundle/arm/'manifest.json')})
        write(bundle/'bundle.json', {'task':'synthetic-interface-test','backend':'harness',
              'fixture_data':False,'hidden_evaluation_allowed':True,'entries':entries,
              'upstream':{'repository':'synthetic-test','revision':'fixed'}})
        write(bundle/'protocol.json', {'scope':'synthetic mock interface only; not real research'})
        return bundle

    def test_seven_item_comparison_deduplicates_b0_and_preserves_manifests(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            original=self.real_like_bundle(root/'original')
            strong=self.real_like_bundle(root/'strong')
            output=combine(original,strong,root/'comparison')
            from research.common import read
            info=read(output/'bundle.json')
            self.assertEqual(len(info['entries']),7)
            self.assertEqual(sum(e['name']=='B0' for e in info['entries']),1)
            for entry in info['entries']:
                verify_manifest(output/entry['name'])
            with patch('evaluation.run_bundle.subprocess.run',return_value=subprocess.CompletedProcess([],0,'ok','')) as docker:
                run(output,root/'task',root/'results',public_only=True)
            self.assertEqual(docker.call_count,8)  # one build, seven fresh containers

    def test_comparison_rejects_different_baselines(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            original=self.real_like_bundle(root/'original')
            strong=self.real_like_bundle(root/'strong')
            (strong/'B0/methods/main/solver.py').write_text('def solve(data): return {"different":True}')
            write(strong/'B0/manifest.json', {p.relative_to(strong/'B0').as_posix():sha(p)
                  for p in (strong/'B0').rglob('*') if p.is_file() and p.name!='manifest.json'})
            from research.common import read
            info=read(strong/'bundle.json')
            info['entries'][0]['frozen_manifest_sha256']=sha(strong/'B0/manifest.json')
            write(strong/'bundle.json',info)
            with self.assertRaisesRegex(ValueError,'B0 differs'):
                combine(original,strong,root/'comparison')
            self.assertFalse((root/'comparison').exists())


if __name__=='__main__':unittest.main()
