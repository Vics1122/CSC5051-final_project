"""Objective/validity tests, not expected benchmark scores."""
import time
import unittest
from unittest.mock import patch

import numpy as np
from research import strong_solver as solver
from research.evaluate import validate_source
from pathlib import Path


class StrongSolverChecks(unittest.TestCase):
    def test_tabu_best_objective_is_actual_edge_count(self):
        rng=np.random.default_rng(17)
        n,k=35,3
        edges=np.asarray([(u,v) for u in range(n) for v in range(u+1,n)
                          if rng.random()<0.4],dtype=np.int32)
        adj=[np.asarray([int(v) if u==x else int(u) for u,v in edges if u==x or v==x],dtype=np.int32)
             for x in range(n)]
        start=solver.greedy(adj,k,rng)
        colors,reported,_=solver.tabu(adj,k,start,time.monotonic()+0.1,rng)
        actual=solver.count_conflicts(colors,edges[:,0],edges[:,1])
        self.assertEqual(reported,actual)
        self.assertLessEqual(actual,solver.count_conflicts(start,edges[:,0],edges[:,1]))
        self.assertTrue(np.all((0<=colors)&(colors<k)))

    def test_all_strategies_return_valid_colors_on_disconnected_and_dense_graphs(self):
        graphs=[{'n_vertices':7,'edges':[],'target_k':3},
                {'n_vertices':12,'edges':[(u,v) for u in range(12) for v in range(u+1,12)],'target_k':3},
                {'n_vertices':3,'edges':[(0,1),(1,2)],'target_k':1}]
        for strategy in ['numpy_tabu','multistart','ils','gpx','portfolio']:
            with patch.object(solver,'STRATEGY',strategy),patch.object(solver,'SEARCH_SECONDS',0.12):
                results=solver.solve({'instances':graphs})['colorings']
            for inst,colors in zip(graphs,results):
                self.assertEqual(len(colors),inst['n_vertices'])
                self.assertTrue(all(type(c) is int and 0<=c<inst['target_k'] for c in colors))

    def test_source_passes_task_development_allowlist(self):
        validate_source(Path(solver.__file__).read_text(encoding='utf-8'))

    def test_gpx_and_partial_landscape_respect_output_contract(self):
        n,k=20,3
        edges=np.asarray([(v,(v+1)%n) for v in range(n)],dtype=np.int32)
        adj=[np.asarray([(v-1)%n,(v+1)%n],dtype=np.int32) for v in range(n)]
        first=np.arange(n,dtype=np.int32)%2
        second=1-first
        rng=np.random.default_rng(51)
        child=solver.gpx(first,second,adj,k,rng)
        self.assertEqual(solver.count_conflicts(child,edges[:,0],edges[:,1]),0)
        start=np.zeros(n,dtype=np.int32)
        completed=solver.partial_search(start,adj,k,time.monotonic()+0.1,rng)
        self.assertEqual(len(completed),n)
        self.assertTrue(np.all((0<=completed)&(completed<k)))


if __name__=='__main__':unittest.main()
