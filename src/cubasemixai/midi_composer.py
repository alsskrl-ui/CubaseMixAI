"""Original Codex-driven MIDI composition, note editing and optional transcription."""
import math
import random
from pathlib import Path

import mido

from .midi_track import _read


def _int(v, lo, hi, label):
    if type(v) is not int or not lo <= v <= hi: raise ValueError(f'{label}: integer {lo}..{hi} required')
    return v


def _num(v, lo, hi, label):
    if type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f'{label}: finite value {lo}..{hi} required')
    return v


def _save(mid, output):
    path = Path(output).expanduser().resolve()
    if path.suffix.lower() not in {'.mid', '.midi'} or path.exists():
        raise ValueError('Choose a new .mid/.midi path; existing files are never overwritten')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream: mid.save(file=stream)
    return {'output': str(path), 'cubase_part_modified': False,
            'next': 'Inspect the MIDI, then remote_import_midi; confirm Cubase routing, position and tempo options.'}


def _events(track):
    tick = 0
    for msg in track:
        tick += msg.time
        yield tick, msg


def _notes(track, channel):
    active, notes = {}, []
    for tick, msg in _events(track):
        if getattr(msg, 'channel', None) != channel or msg.type not in ('note_on', 'note_off'): continue
        if msg.type == 'note_on' and msg.velocity:
            active.setdefault(msg.note, []).append((tick, msg.velocity))
        else:
            if not active.get(msg.note): raise ValueError('Unmatched note-off')
            start, velocity = active[msg.note].pop(0)
            if tick <= start: raise ValueError('Notes must have positive duration')
            notes.append((start, tick, msg.note, velocity))
    if any(active.values()): raise ValueError('Unmatched note-on')
    return sorted(notes)


def _rebuild(events, end):
    track, last = mido.MidiTrack(), 0
    for tick, order, msg in sorted(events, key=lambda x: (x[0], x[1])):
        if tick > 0x0fffffff: raise ValueError('MIDI time limit exceeded')
        track.append(msg.copy(time=tick-last)); last = tick
    track.append(mido.MetaMessage('end_of_track', time=max(0,end-last)))
    return track


def compose_midi(output_midi: str, tracks: list[dict], tempo_bpm: float = 120,
                 numerator: int = 4, denominator: int = 4, ticks_per_beat: int = 480) -> dict:
    """Render Codex-composed melody/chords/bass/drums as a new multi-track MIDI.

    Codex translates natural language into tracks [{name, channel:1..16, program?:0..127,
    notes:[{beat:0-based quarter-note offset,duration:beats,pitch:0..127 OR pitches:[...],velocity:1..127}]}].
    Chords use pitches; drums normally channel 10 and GM note numbers (kick36/snare38/hat42).
    Tempo/meter are constant. This tool validates events, it is not a separate text-generation model.
    """
    _num(tempo_bpm,4,1000,'tempo');_int(numerator,1,32,'numerator')
    if type(denominator) is not int or denominator not in (1,2,4,8,16,32): raise ValueError('Invalid denominator')
    _int(ticks_per_beat,24,32767,'PPQN')
    if not isinstance(tracks,list) or not 1 <= len(tracks) <= 64: raise ValueError('Use 1..64 tracks')
    mid = mido.MidiFile(type=1,ticks_per_beat=ticks_per_beat)
    mid.tracks.append(mido.MidiTrack([mido.MetaMessage('set_tempo',tempo=mido.bpm2tempo(tempo_bpm)),
        mido.MetaMessage('time_signature',numerator=numerator,denominator=denominator)]))
    total=0
    for spec in tracks:
        ch=_int(spec['channel'],1,16,'channel')-1
        name=spec['name']
        if not isinstance(name,str) or not 1<=len(name)<=128: raise ValueError('Track name needs 1..128 characters')
        events=[(0,-2,mido.MetaMessage('track_name',name=name))];occupied={}
        if 'program' in spec:
            events.append((0,-1,mido.Message('program_change',channel=ch,program=_int(spec['program'],0,127,'program'))))
        if not isinstance(spec['notes'],list) or len(spec['notes'])>50000: raise ValueError('Too many notes')
        for note in spec['notes']:
            if ('pitch' in note)==('pitches' in note): raise ValueError('Specify pitch or pitches')
            pitches=note.get('pitches',[note.get('pitch')])
            if not isinstance(pitches,list) or not 1<=len(pitches)<=16: raise ValueError('Chord requires 1..16 pitches')
            for p in pitches:_int(p,0,127,'pitch')
            if len(set(pitches))!=len(pitches):raise ValueError('Duplicate chord pitch')
            beat=_num(note['beat'],0,1000000,'beat');duration=_num(note['duration'],.000001,1000000,'duration')
            start=round(beat*ticks_per_beat);end=round((beat+duration)*ticks_per_beat)
            if end<=start: raise ValueError('Note shorter than one tick')
            velocity=_int(note.get('velocity',90),1,127,'velocity')
            for pitch in pitches:
                occupied.setdefault(pitch,[]).append((start,end))
                events.extend([(start,1,mido.Message('note_on',channel=ch,note=pitch,velocity=velocity)),
                               (end,0,mido.Message('note_off',channel=ch,note=pitch,velocity=0))])
                total+=1
            if total>50000:raise ValueError('Total note limit 50000 exceeded')
        for intervals in occupied.values():
            intervals.sort()
            if any(b[0]<a[1] for a,b in zip(intervals,intervals[1:])):
                raise ValueError('Overlapping identical pitches on one track/channel')
        mid.tracks.append(_rebuild(events,max(e[0] for e in events)))
    return {**_save(mid,output_midi),'tracks':len(tracks),'notes':total,'tempo_bpm':tempo_bpm}


def inspect_midi_notes(input_midi: str, track_index: int, channel: int = 1,
                       offset: int = 0, limit: int = 256) -> dict:
    """Read actual notes (paged) for Codex variation, continuation or harmonization. Channel 1..16."""
    source,digest,mid=_read(input_midi)
    _int(track_index,0,len(mid.tracks)-1,'track');_int(channel,1,16,'channel')
    _int(offset,0,1000000,'offset');_int(limit,1,1024,'limit')
    notes=_notes(mid.tracks[track_index],channel-1);tpb=mid.ticks_per_beat
    return {'input':str(source),'sha256':digest,'track_index':track_index,'channel':channel,'total_notes':len(notes),
            'notes':[{'beat':s/tpb,'duration':(e-s)/tpb,'pitch':p,'velocity':v} for s,e,p,v in notes[offset:offset+limit]],
            'next_offset':offset+limit if offset+limit<len(notes) else None}


def transform_midi_notes(input_midi: str, output_midi: str, track_index: int, channel: int = 1,
                          transpose: int = 0, quantize_beats: float = 0,
                          humanize_beats: float = 0, velocity_jitter: int = 0,
                          repeat_count: int = 0, repeat_start_beat: float | None = None,
                          seed: int = 1, expected_sha256: str | None = None) -> dict:
    """Create a MIDI copy with targeted note transpose/quantize/humanize/repetition.

    Other tracks, tempo and non-note events are preserved at original ticks.
    repeat_count adds copies of the selected channel's whole phrase; controls are NOT repeated.
    repeat_start_beat is the first copy's start (quarter-note beats); default is phrase end.
    Codex uses inspect_midi_notes + compose_midi for genuinely newly composed continuation/harmony.
    """
    source,digest,mid=_read(input_midi)
    if expected_sha256 is not None and expected_sha256!=digest:raise ValueError('Source hash changed')
    if Path(output_midi).expanduser().resolve()==source:raise ValueError('Cannot overwrite source')
    _int(track_index,0,len(mid.tracks)-1,'track');_int(channel,1,16,'channel');_int(transpose,-48,48,'transpose')
    _num(quantize_beats,0,4,'quantize');_num(humanize_beats,0,.25,'humanize')
    _int(velocity_jitter,0,32,'velocity jitter');_int(repeat_count,0,64,'repeat count');_int(seed,0,2**32-1,'seed')
    track=mid.tracks[track_index];notes=_notes(track,channel-1)
    if not notes:raise ValueError('No notes on selected channel')
    if len(notes)*(repeat_count+1)>50000:raise ValueError('Total note limit exceeded')
    tpb=mid.ticks_per_beat;first=min(n[0] for n in notes);last=max(n[1] for n in notes);span=last-first
    copy_start=last if repeat_start_beat is None else round(_num(repeat_start_beat,0,1000000,'repeat start')*tpb)
    if repeat_count and copy_start<last:raise ValueError('Repetitions must start after the original phrase')
    events=[(t,2,m.copy()) for t,m in _events(track) if m.type!='end_of_track' and
            not (getattr(m,'channel',None)==channel-1 and m.type in ('note_on','note_off'))]
    rng=random.Random(seed);intervals={}
    for rep in range(repeat_count+1):
        for start,end,pitch,velocity in notes:
            shift=0 if rep==0 else copy_start-first+(rep-1)*span
            when=start+shift
            if quantize_beats:when=round(when/(quantize_beats*tpb))*(quantize_beats*tpb)
            when=max(0,round(when+rng.uniform(-humanize_beats,humanize_beats)*tpb))
            finish=when+end-start;pitch+=transpose
            _int(pitch,0,127,'transposed pitch')
            velocity=max(1,min(127,velocity+rng.randint(-velocity_jitter,velocity_jitter)))
            intervals.setdefault(pitch,[]).append((when,finish))
            events.extend([(when,1,mido.Message('note_on',channel=channel-1,note=pitch,velocity=velocity)),
                           (finish,0,mido.Message('note_off',channel=channel-1,note=pitch,velocity=0))])
    for spans in intervals.values():
        spans.sort()
        if any(b[0]<a[1] for a,b in zip(spans,spans[1:])):raise ValueError('Transform overlaps identical pitches; reduce timing edits')
    mid.tracks[track_index]=_rebuild(events,max(sum(m.time for m in track),max(e[0] for e in events)))
    from .analysis import fingerprint
    if fingerprint(str(source))!=digest:raise ValueError('Source changed during editing')
    return {**_save(mid,output_midi),'source_sha256':digest,'notes':len(notes)*(repeat_count+1),'seed':seed,
            'warning':'Existing controller events stay at original ticks; repetitions copy notes only.'}


def transcribe_audio_midi(input_audio: str, output_midi: str) -> dict:
    """Optional local Basic Pitch WAV-to-MIDI transcription. Requires pip install -e '.[transcription]'.

    Best for isolated pitched instruments, not mixed-song stem separation or drum transcription.
    Generated timing is in seconds using a 120 BPM MIDI map, not inferred project tempo/bars.
    No audio is uploaded by this tool. Model accuracy and instrument-specific results need review.
    """
    import soundfile as sf
    source=Path(input_audio).expanduser().resolve(strict=True)
    info=sf.info(source)
    if info.format not in {'WAV','WAVEX','RF64'} or info.channels not in (1,2) or not 0<info.duration<=300:
        raise ValueError('Use mono/stereo WAV no longer than 5 minutes')
    dest=Path(output_midi).expanduser().resolve()
    if dest.exists() or dest.suffix.lower() not in {'.mid','.midi'}:raise ValueError('Choose a new MIDI file')
    try:
        from basic_pitch.inference import predict
    except ImportError as exc:
        raise ValueError('Install optional transcription dependencies: python -m pip install -e ".[transcription]" (Python 3.11 recommended)') from exc
    from .analysis import fingerprint
    digest=fingerprint(str(source))
    _,_,events=predict(str(source))
    if fingerprint(str(source))!=digest:raise ValueError('Audio changed during transcription')
    notes=[{'beat':float(start)*2,'duration':float(end-start)*2,'pitch':int(pitch),
            'velocity':max(1,min(127,round(float(amplitude)*127)))} for start,end,pitch,amplitude,*_ in events]
    if not notes:raise ValueError('No pitched notes detected')
    result=compose_midi(output_midi,[{'name':'Audio transcription','channel':1,'notes':notes}])
    return {**result,'source_sha256':digest,'transcription_engine':'basic-pitch',
            'warning':'Review detected notes. 120 BPM time map preserves seconds; no project tempo or beat alignment inferred.'}
