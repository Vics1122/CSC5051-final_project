import copy
import tempfile
import unittest
from pathlib import Path

from research.campaign import build_context, parse_response, prompt
from research.common import digest, read, write
from research.evaluate import better, validate_source
from research.export import verify_manifest
from research.memory import H0, select, validate


class ResearchChecks(unittest.TestCase):
    def setUp(self):
        self.protocol={'history_byte_limit':3500}
        self.history=[{'trial':i,'hypothesis':str(i),'category':c,'delta_conflicts':d,'seconds':.1}
                      for i,c,d in [(1,'regressed',2),(2,'accepted',-1),(3,'tied',0),(4,'invalid',None)]]

    def context(self, arm, policy=None):
        return build_context(arm,'best code','baseline code',{'total_conflicts':10,'failures':0},
                             {'total_conflicts':4,'failures':0},self.history,policy or H0,self.protocol)

    def test_g2_never_inherits_selected_source(self):
        x=self.context('G2_memory')
        self.assertEqual(x['source'],'baseline code')
        self.assertEqual(x['source_feedback']['total_conflicts'],10)
        self.assertNotIn('best code',prompt('solver',x))

    def test_g1_inherits_code_but_cannot_change_policy(self):
        changed={**H0,'mode':'priority','recent_slots':0}
        x=self.context('G1_algorithm',changed)
        self.assertEqual(x['source'],'best code');self.assertEqual(x['memory_policy'],H0)

    def test_g3_inherits_both_and_history_changes(self):
        changed={**H0,'mode':'priority','recent_slots':0}
        x=self.context('G3_combined',changed)
        self.assertEqual(x['source'],'best code')
        self.assertEqual(x['memory_policy'],changed)
        self.assertNotEqual(x['history'],x['counterfactual_H0_history'])

    def test_memory_does_not_change_security_or_budget(self):
        for p in [{**H0,'permissions':'all'},{**H0,'recent_slots':4},{**H0,'deduplicate':1},
                  {**H0,'summary_fields':['hypothesis']}]:
            with self.subTest(p=p),self.assertRaises(ValueError):validate(p)

    def test_unicode_budget_and_history_window(self):
        for r in self.history:r['hypothesis']='汉字'*600
        rows=select(self.history,H0,400)
        import json
        self.assertLessEqual(len(json.dumps(rows,ensure_ascii=False).encode()),400)
        self.assertLessEqual(len(rows),3)

    def test_no_regressions_or_failures_accepted(self):
        base={'failures':0,'total_conflicts':10}
        self.assertTrue(better({'failures':0,'total_conflicts':9},base))
        for candidate in [{'failures':0,'total_conflicts':10},{'failures':0,'total_conflicts':11},
                          {'failures':1,'total_conflicts':None}]:
            self.assertFalse(better(candidate,base))

    def test_candidate_source_restrictions(self):
        validate_source('from __future__ import annotations\nimport gc_lib\ndef solve(data):\n return {}\n')
        for code in ['import os\ndef solve(data): return {}','def solve(data): return open("x")',
                     'def solve(data): return (1).__class__','def solve(other): return {}']:
            with self.subTest(code=code),self.assertRaises(ValueError):validate_source(code)

    def test_response_json_fences(self):
        self.assertEqual(parse_response('```json\n{"x":1}\n```'),{'x':1})
        with self.assertRaises(ValueError):parse_response('not json')

    def test_frozen_manifest_detects_changed_and_extra_files(self):
        from research.common import sha
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'solver.py').write_text('original')
            write(root/'manifest.json',{'solver.py':sha(root/'solver.py')});verify_manifest(root)
            (root/'extra.py').write_text('extra')
            with self.assertRaises(ValueError):verify_manifest(root)
            (root/'extra.py').unlink();(root/'solver.py').write_text('changed')
            with self.assertRaises(ValueError):verify_manifest(root)

    def test_prompt_does_not_leak_counterfactual(self):
        x=self.context('G3_combined');x['counterfactual_H0_history']=[{'secret_audit_only':True}]
        self.assertNotIn('secret_audit_only',prompt('solver',x))

    def test_strong_plan_is_shared_without_changing_arm_boundaries(self):
        self.protocol.update(research_brief='public algorithm redesign',algorithm_plan=['numpy','gpx'])
        contexts=[self.context(arm) for arm in ['G1_algorithm','G2_memory','G3_combined']]
        self.assertTrue(all(c['shared_trial_focus']=='gpx' for c in contexts))
        self.assertTrue(all(c['research_brief']=='public algorithm redesign' for c in contexts))
        self.assertEqual(contexts[1]['source'],'baseline code')
        self.assertNotIn('best code',prompt('solver',contexts[1]))
        self.assertIn('Substantial algorithm redesign is allowed',prompt('solver',contexts[0]))
        self.assertNotIn('Make one small, concrete change',prompt('solver',contexts[0]))

    def test_harness_reports_underlying_turn_error(self):
        from research.harness_worker import error_message
        event={'events':[{'data':{'reason':{'kind':'error','error':{'message':'registry unavailable'}}}}]}
        self.assertEqual(error_message(event),'registry unavailable')
        self.assertIsNone(error_message({'finish_reason':'completed'}))

    def test_official_harness_uses_messages_endpoint(self):
        from research.harness_worker import harness_base_url
        self.assertEqual(harness_base_url(None),'https://api.deepseek.com/anthropic')
        self.assertEqual(harness_base_url('https://api.deepseek.com/'),'https://api.deepseek.com/anthropic')
        self.assertEqual(harness_base_url('http://127.0.0.1:1234'),'http://127.0.0.1:1234')


if __name__=='__main__':unittest.main()
