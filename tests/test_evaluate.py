from evaluation.evaluate import metrics,run

def test_metrics(): assert metrics(['a','b','c'],['a','b'],3)==(2/3,1)
def test_metrics_missing(): assert metrics(['x'],['a'],3)==(0,0)
def test_evaluation_smoke():
    r=run([{'query':'free parking','relevant':['parking'],'contains':'12 free parking spaces'}]);assert r['summary']['response_accuracy']==1 and r['summary']['timed_calls']==20
