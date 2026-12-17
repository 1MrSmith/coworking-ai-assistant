from evaluation.load_test import measure


def test_measure_success_counts():
    r=measure('demo',range(4),lambda x:x,2)
    assert r['successes']==4 and r['errors']==[] and r['p95_ms']>=0


def test_measure_captures_error():
    def worker(x):
        if x==1: raise ValueError('synthetic')
    r=measure('demo',range(3),worker,2)
    assert r['successes']==2 and r['errors']==['ValueError']
