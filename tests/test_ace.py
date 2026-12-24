import asyncio
import io
import json

import httpx
import mido
import numpy as np
import pytest
import soundfile as sf

from cubasemixai import ace


@pytest.fixture
def service(monkeypatch, tmp_path):
    wav = tmp_path / '원본.wav'
    sf.write(wav, np.zeros(16000), 16000)
    buf = io.BytesIO()
    midi = mido.MidiFile()
    midi.add_track()
    midi.save(file=buf)
    calls = []
    state = dict(status='complete', stems=[{'name':'bass'}], models={'htdemucs':{'available':True}},
                 tools={'midi':{'test':{'available':True}}}, job={'kind':'midi','track':'bass','status':'complete'})
    def handle(req):
        assert req.url.host == '127.0.0.1'
        path = req.url.path
        calls.append(req)
        if path == '/api/identity':
            return httpx.Response(200,json={'service':'acemusic'})
        if path == '/api/library/upload':
            assert req.content == wav.read_bytes() and req.headers['x-filename'].startswith('%')
            return httpx.Response(200,json={'id':'id'})
        if path == '/api/sessions':
            assert json.loads(req.content)['duration'] == 10
            return httpx.Response(200,json={'id':'id','status':'queued'})
        if path == '/api/sessions/id':
            return httpx.Response(200,json={'status':'complete'})
        if path == '/api/sessions/id/stems':
            if req.method=='POST': assert json.loads(req.content)=={'model':'htdemucs'}
            return httpx.Response(200,json=state)
        if path == '/api/sessions/id/stems/bass/notes':
            assert json.loads(req.content)=={'model':'test'}
            return httpx.Response(200,json={'job':{'status':'running'}})
        if path == '/api/sessions/id/stems/bass/notes.mid':
            return httpx.Response(200,content=buf.getvalue())
        if path in ('/api/sessions/id/wav','/api/sessions/id/stems/bass/audio.wav'):
            return httpx.Response(200,content=wav.read_bytes())
        raise AssertionError(path)
    client = httpx.Client
    monkeypatch.setattr(ace.httpx,'Client',lambda **kw:client(transport=httpx.MockTransport(handle),**kw))
    return wav, calls, state


def test_submit_poll_export_import(service,tmp_path,monkeypatch):
    wav, calls, state = service
    assert ace.ace_generate('test',duration=10)['status']=='queued'
    assert ace.ace_separate_stems(str(wav))['started']
    assert ace.ace_transcribe('id','test','bass')['state']['job']['status']=='running'
    monkeypatch.setattr(ace,'remote_import_midi',lambda p: {'status':'file_submitted'})
    dest = str(tmp_path/'bass.mid')
    assert ace.ace_import_cubase('id',dest,'bass')['import']['status']=='file_submitted'
    with pytest.raises(ValueError): ace.ace_export('id',dest,'bass')
    state['job']['status']='failed'
    with pytest.raises(ValueError): ace.ace_export('id',str(tmp_path/'retry.mid'),'bass')


def test_reference_and_roughmix(service,tmp_path,monkeypatch):
    folder = tmp_path/'session'
    result = ace.ace_reference_analysis('id',str(folder))
    assert 'bass' in result['stems']
    manifest = folder/'roughmix.json'
    manifest.write_text('{"reference_wav":"reference.wav"}')
    monkeypatch.setattr(ace,'roughmix_analyze',lambda path,target,step: {'target':target})
    assert ace.ace_roughmix(str(folder),str(manifest))['roughmix']['target']==-6
    (folder/'stems/reference/bass.wav').write_bytes(b'changed')
    with pytest.raises(ValueError): ace.ace_roughmix(str(folder),str(manifest))


def test_no_duplicate_running_job_or_traversal(service):
    wav, calls, state = service
    state['status']='running'
    assert not ace.ace_separate_stems(session_id='id')['started']
    assert not any(c.method=='POST' for c in calls)
    with pytest.raises(ValueError): ace.ace_status('../x')
    with pytest.raises(ValueError): ace.ace_status(port=80)


def test_registration():
    from cubasemixai.mcp_server import server
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert {name for name in dir(ace) if name.startswith('ace_')} <= names
