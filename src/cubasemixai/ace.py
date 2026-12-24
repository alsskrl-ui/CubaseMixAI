"""Loopback-only ACE Music HTTP bridge. Long jobs return session IDs."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import quote

import httpx
import soundfile as sf

from .analysis import analyze
from .midi_track import _read
from .remote.audio_import import remote_import_midi, remote_import_wav
from .roughmix import roughmix_analyze


def _key(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value):
        raise ValueError('Invalid ACE session or stem name')
    return value


def _json(response):
    response.raise_for_status()
    return response.json()


@contextmanager
def _service(port):
    if type(port) is not int or not 23765 <= port <= 23784:
        raise ValueError('Use the local ACE port reported by acemusic ps (23765..23784)')
    try:
        with httpx.Client(base_url=f'http://127.0.0.1:{port}/api/', trust_env=False,
                          follow_redirects=False, timeout=60) as client:
            identity = _json(client.get('identity'))
            if identity.get('service') != 'acemusic':
                raise ValueError('Not an ACE Music service')
            yield client, identity
    except httpx.HTTPStatusError as exc:
        raise ValueError(f'ACE HTTP {exc.response.status_code} on {exc.request.url.path}') from exc
    except httpx.RequestError as exc:
        raise ValueError('Check acemusic ps and job status before retrying any submission') from exc


def ace_status(session_id: str | None = None, port: int = 23765) -> dict:
    """Read ACE readiness/device or poll an existing generation, separation or MIDI job."""
    with _service(port) as (client, identity):
        if session_id is None:
            return {'identity': identity, 'info': _json(client.get('info'))}
        path = 'sessions/' + _key(session_id)
        song = _json(client.get(path))
        result = {'session_id': session_id, 'status': song['status'], 'error': song.get('error')}
        if song['status'] == 'complete':
            result['separation'] = _json(client.get(path + '/stems'))
        return result


def ace_generate(caption: str, lyrics: str = '', duration: float | None = None,
                 seed: int | None = None, port: int = 23765) -> dict:
    """Start the user's local ACE Music Flash model. Poll ace_status; no Cubase writes."""
    if not caption.strip() or (duration is not None and not .08 <= duration <= 600):
        raise ValueError('Provide a caption and optional 0.08..600 second duration')
    body = dict(caption=caption, lyrics=lyrics)
    if duration is not None:
        body['duration'] = duration
    if seed is not None:
        body['seed'] = seed
    with _service(port) as (client, _):
        song = _json(client.post('sessions', json=body))
    return {'session_id': song['id'], 'status': song['status'], 'batch': song.get('batch', [])}


def ace_separate_stems(input_wav: str | None = None, session_id: str | None = None,
                       model: str | None = None, port: int = 23765) -> dict:
    """Upload one local WAV to ACE library OR reuse a finished session, then start separation.
    If model selection is needed, reuse the returned session_id with an available model.
    """
    if bool(input_wav) == bool(session_id):
        raise ValueError('Specify either input_wav or session_id')
    with _service(port) as (client, _):
        if input_wav:
            wav = Path(input_wav).resolve(strict=True)
            size = wav.stat().st_size
            if size > 300_000_000 or sf.info(wav).format not in {'WAV', 'WAVEX', 'RF64'}:
                raise ValueError('Use a WAV up to 300 MB')
            with wav.open('rb') as data:
                song = _json(client.post('library/upload', content=data,
                             headers={'X-Filename': quote(wav.name), 'Content-Length': str(size),
                                      'Content-Type': 'audio/wav'}))
            session_id = song['id']
        path = 'sessions/' + _key(session_id) + '/stems'
        state = _json(client.get(path))
        if state['status'] == 'running' or (state.get('job') or {}).get('status') == 'running':
            return {'session_id': session_id, 'started': False, 'state': state}
        available = [k for k, v in state['models'].items() if v.get('available')]
        if model is None and len(available) == 1:
            model = available[0]
        if model not in available:
            return {'session_id': session_id, 'started': False, 'models': state['models'],
                    'next': 'Install/select an available separator, then reuse session_id'}
        state = _json(client.post(path, json={'model': model}))
        return {'session_id': session_id, 'started': True, 'state': state}


def ace_transcribe(session_id: str, model: str, stem: str = 'mix', port: int = 23765) -> dict:
    """Submit a finished ACE mix or stem to an installed tools.midi model. Poll separation.job."""
    path = f'sessions/{_key(session_id)}/stems'
    with _service(port) as (client, _):
        state = _json(client.get(path))
        models = state.get('tools', {}).get('midi', {})
        if not models.get(model, {}).get('available'):
            raise ValueError('Choose an available tools.midi model from ace_status')
        if stem != 'mix' and stem not in [s['name'] for s in state.get('stems', [])]:
            raise ValueError('Unknown stem')
        return {'session_id': session_id, 'state': _json(client.post(
            f'{path}/{_key(stem)}/notes', json={'model': model}))}


def ace_export(session_id: str, output: str, stem: str = 'mix', port: int = 23765) -> dict:
    """Save finished ACE mix/stem WAV or completed transcription .mid to a new local file."""
    base = 'sessions/' + _key(session_id)
    dest = Path(output).expanduser().resolve()
    suffix = dest.suffix.lower()
    if suffix not in {'.mid', '.midi', '.wav'} or dest.exists():
        raise ValueError('Specify a new WAV or MIDI path')
    track = f'{base}/stems/{_key(stem)}'
    midi = suffix != '.wav'
    path = track + '/notes.mid' if midi else base + '/wav' if stem == 'mix' else track + '/audio.wav'
    with _service(port) as (client, _):
        if _json(client.get(base))['status'] != 'complete':
            raise ValueError('Song is not complete')
        if midi or stem != 'mix':
            state = _json(client.get(base + '/stems'))
            job = state.get('job') or {}
            if stem != 'mix' and (state['status'] != 'complete' or state.get('last_attempt')):
                raise ValueError('Check separation status and last_attempt before exporting stems')
            if midi and (job.get('status') == 'running' or
                         (job.get('track') == stem and job.get('kind') == 'midi' and job.get('status') != 'complete')):
                raise ValueError('Transcription not complete')
        dest.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=dest.parent) as folder:
            tmp = Path(folder) / ('download' + suffix)
            with client.stream('GET', path) as response, tmp.open('wb') as stream:
                response.raise_for_status()
                for block in response.iter_bytes():
                    if stream.tell() + len(block) > (64*1024**2 if midi else 600_000_000):
                        raise ValueError('ACE export exceeds size limit')
                    stream.write(block)
            if midi:
                _read(tmp)
            elif sf.info(tmp).format not in {'WAV', 'WAVEX', 'RF64'}:
                raise ValueError('Invalid WAV export')
            import os
            os.link(tmp, dest)
    return {'output': str(dest), 'session_id': session_id, 'stem': stem}


def ace_reference_analysis(session_id: str, output_dir: str, port: int = 23765) -> dict:
    """Export and measure a finished mix and all separated WAVs in a new folder."""
    state = ace_status(session_id, port).get('separation') or {}
    if state.get('status') != 'complete' or not state.get('stems') or state.get('last_attempt'):
        raise ValueError('Check separation completion and last_attempt via ace_status')
    folder = Path(output_dir).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    paths = {'mix': folder / 'reference.wav'}
    for entry in state['stems']:
        name = _key(entry['name'])
        if name in paths:
            raise ValueError('Duplicate or reserved stem name')
        paths[name] = folder / 'stems' / 'reference' / (name + '.wav')
    reports = {}
    for name, path in paths.items():
        ace_export(session_id, str(path), name, port)
        reports[name] = analyze(str(path))
    result = {'session_id': session_id, 'reference': reports.pop('mix'), 'stems': reports,
              'model': state.get('model'), 'license': state.get('license')}
    report = folder / 'analysis' / 'ace.json'
    report.parent.mkdir()
    report.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    return result


def ace_roughmix(reference_dir: str, manifest_path: str, target_peak_dbfs: float = -6,
                 max_volume_step_db: float = 2) -> dict:
    """Use an ACE analysis and local roughmix manifest. No writes to Cubase.
    Full reference drives volume fit. Stem measurements are evidence for agent review only.
    """
    from .analysis import fingerprint
    folder = Path(reference_dir).resolve()
    report = json.loads((folder/'analysis'/'ace.json').read_text(encoding='utf-8'))
    wav = folder / 'reference.wav'
    if fingerprint(str(wav)) != report['reference']['sha256']:
        raise ValueError('Reference changed since ACE analysis')
    manifest = Path(manifest_path).resolve(strict=True)
    cfg = json.loads(manifest.read_text(encoding='utf-8'))
    if (manifest.parent/cfg['reference_wav']).resolve() != wav:
        raise ValueError('Set manifest reference_wav to the analyzed reference.wav')
    for name, measurement in report['stems'].items():
        if fingerprint(str(folder/'stems'/'reference'/(_key(name)+'.wav'))) != measurement['sha256']:
            raise ValueError('Reference stem changed since ACE analysis')
    return {'roughmix': roughmix_analyze(str(manifest), target_peak_dbfs, max_volume_step_db),
            'reference_stems_for_review': report['stems']}


def ace_import_cubase(session_id: str, output: str, stem: str = 'mix', port: int = 23765) -> dict:
    """Export a new file then submit it to Cubase 15 on Windows. Confirm routing in Cubase."""
    saved = ace_export(session_id, output, stem, port)
    submit = remote_import_wav if saved['output'].lower().endswith('.wav') else remote_import_midi
    try:
        return {**saved, 'import': submit(saved['output'])}
    except (ValueError, OSError, RuntimeError, ImportError) as exc:
        return {**saved, 'import': 'unconfirmed', 'error': str(exc)}
