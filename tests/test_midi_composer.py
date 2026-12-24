import asyncio
import sys
import types
import mido
import numpy as np
import pytest
import soundfile as sf
from cubasemixai.midi_composer import compose_midi,inspect_midi_notes,transform_midi_notes,transcribe_audio_midi


@pytest.fixture
def source(tmp_path):
    p=tmp_path/'source.mid'
    compose_midi(str(p),[
        {'name':'Chords','channel':1,'notes':[{'beat':0,'duration':1,'pitches':[60,64,67]},{'beat':2,'duration':1,'pitch':62}]},
        {'name':'Drums','channel':10,'notes':[{'beat':0,'duration':.25,'pitch':36}]}],tempo_bpm=90,numerator=3)
    return p


def test_composition_chords_drums_and_paging(source):
    mid=mido.MidiFile(source)
    assert len(mid.tracks)==3 and mid.tracks[0][0].tempo==mido.bpm2tempo(90)
    assert mid.tracks[0][1].numerator==3
    assert next(m for m in mid.tracks[2] if m.type=='note_on').channel==9
    info=inspect_midi_notes(str(source),1,limit=2)
    assert info['total_notes']==4 and info['next_offset']==2
    assert {n['pitch'] for n in inspect_midi_notes(str(source),1)['notes']}=={60,64,67,62}


def test_transform_preserves_source_tempo_other_track_and_repeats(source,tmp_path):
    original=source.read_bytes();dest=tmp_path/'variant.mid'
    info=inspect_midi_notes(str(source),1)
    transform_midi_notes(str(source),str(dest),1,transpose=12,repeat_count=1,repeat_start_beat=4,expected_sha256=info['sha256'])
    assert source.read_bytes()==original
    a,b=mido.MidiFile(source),mido.MidiFile(dest)
    assert a.tracks[0]==b.tracks[0] and a.tracks[2]==b.tracks[2]
    notes=inspect_midi_notes(str(dest),1)['notes']
    assert len(notes)==8 and notes[4]['beat']==4
    assert notes[0]['pitch']==72


def test_deterministic_humanize(source,tmp_path):
    a,b=tmp_path/'a.mid',tmp_path/'b.mid'
    for p in (a,b):transform_midi_notes(str(source),str(p),1,humanize_beats=.05,velocity_jitter=10,seed=42)
    assert a.read_bytes()==b.read_bytes()


@pytest.mark.parametrize('bad',[
    {'beat':-1,'duration':1,'pitch':60}, {'beat':0,'duration':0,'pitch':60},
    {'beat':0,'duration':1,'pitch':128}, {'beat':0,'duration':1,'pitches':[60,60]},
    {'beat':float('nan'),'duration':1,'pitch':60}])
def test_invalid_notes_no_file(tmp_path,bad):
    p=tmp_path/'bad.mid'
    with pytest.raises(ValueError):compose_midi(str(p),[{'name':'test','channel':1,'notes':[bad]}])
    assert not p.exists()


def test_overwrite_hash_overlap_and_range_rejected(source,tmp_path):
    with pytest.raises(ValueError):compose_midi(str(source),[{'name':'test','channel':1,'notes':[]}])
    for kwargs in ({'expected_sha256':'changed'},{'transpose':49},{'repeat_count':1,'repeat_start_beat':0}):
        with pytest.raises(ValueError):transform_midi_notes(str(source),str(tmp_path/'x.mid'),1,**kwargs)
    with pytest.raises(ValueError):compose_midi(str(tmp_path/'x.mid'),[{'name':'test','channel':1,'notes':[
        {'beat':0,'duration':2,'pitch':60},{'beat':1,'duration':1,'pitch':60}]}])


def test_transcription_adapter_with_mock_model(tmp_path,monkeypatch):
    path=tmp_path/'tone.wav';sf.write(path,np.zeros(16000),16000)
    module=types.ModuleType('basic_pitch.inference')
    module.predict=lambda path: (None,None,[(.5,1.,60,.8,None)])
    monkeypatch.setitem(sys.modules,'basic_pitch',types.ModuleType('basic_pitch'))
    monkeypatch.setitem(sys.modules,'basic_pitch.inference',module)
    output=tmp_path/'transcribed.mid'
    result=transcribe_audio_midi(str(path),str(output))
    note=inspect_midi_notes(str(output),1)['notes'][0]
    assert note['beat']==1 and note['duration']==1 and note['pitch']==60
    assert result['transcription_engine']=='basic-pitch'


def test_missing_transcription_install_message(tmp_path,monkeypatch):
    path=tmp_path/'tone.wav';sf.write(path,np.zeros(16000),16000)
    monkeypatch.setitem(sys.modules,'basic_pitch.inference',None)
    with pytest.raises(ValueError,match='Install optional'):transcribe_audio_midi(str(path),str(tmp_path/'x.mid'))


def test_mcp_registration():
    from cubasemixai.mcp_server import server
    async def run():
        names={t.name for t in await server.list_tools()}
        assert {'compose_midi','inspect_midi_notes','transform_midi_notes','transcribe_audio_midi'}<=names
        assert len(names)==63
    asyncio.run(run())
