import pytest
from coworking.vector_store import VectorStore

def test_search_ranks_parking(demo):
    bot,_=demo; assert bot.store.search('free parking bicycle',1)[0]['id']=='parking'
def test_vectors_survive_reopen(demo):
    bot,_=demo; assert VectorStore(bot.store.path).search('wireless internet')[0]['id']=='wifi'
def test_unknown_query(demo):
    assert demo[0].store.search('gluon hadron')==[]
def test_invalid_k(demo):
    with pytest.raises(ValueError): demo[0].store.search('parking',0)
