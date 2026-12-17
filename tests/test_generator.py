from unittest.mock import patch
from coworking.generator import GroundedGenerator

def test_extractive_grounded(): assert GroundedGenerator().generate('q',[{'text':'Known fact'}])=='Known fact'
def test_no_context(): assert 'could not find' in GroundedGenerator().generate('q',[])
def test_local_model_failure_falls_back():
    with patch('urllib.request.urlopen',side_effect=OSError): assert GroundedGenerator('local').generate('q',[{'id':'a','text':'Known fact'}])=='Known fact'
def test_local_adapter_contract():
    import io,json
    with patch('urllib.request.urlopen',return_value=io.BytesIO(b'{"response":"Grounded reply"}')) as request:
        assert GroundedGenerator('local').generate('q',[{'id':'a','text':'Known fact'}])=='Grounded reply'
        assert request.call_args.args[0].full_url.startswith('http://127.0.0.1:11434/')
        assert 'Known fact' in json.loads(request.call_args.args[0].data)['prompt']
