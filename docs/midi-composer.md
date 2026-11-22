# Codex MIDI 작곡·변주·채보

[MIDI Agent 공식 페이지](https://www.midiagent.com/ko)의 생성·확장·오디오 채보 기능을 참고해 만든 독자적인 MCP 도구입니다. 해당 제품의 코드·플러그인·상용 계정 연동은 포함하지 않습니다. 자연어 해석과 작곡은 현재 Codex가 맡으며 별도 AI API 키가 필요하지 않습니다. VST3/AU/AAX UI를 제공하는 기능은 아닙니다.

## 도구 4개

| 도구 | 기능 |
|---|---|
| `compose_midi` | Codex가 작성한 음표/코드를 검증하고 멜로디·베이스·드럼 등 최대 64트랙 MIDI 생성 |
| `inspect_midi_notes` | MIDI 노트·시작 박·길이·벨로시티를 페이지별 조회 |
| `transform_midi_notes` | 지정 트랙/채널의 조옮김·퀀타이즈·타이밍/벨로시티 humanize·프레이즈 반복 확장 |
| `transcribe_audio_midi` | 선택 설치한 Basic Pitch로 로컬 WAV→MIDI 채보 |

기존 MIDI 곡선·CC 생성·Cubase 가져오기 도구와 함께 씁니다. 파일은 새 경로에만 저장하며 원본을 덮어쓰지 않습니다. Cubase의 기존 파트에 직접 기록하는 기능은 아닙니다.

## Codex에 그대로 요청

```text
compose_midi로 A minor 8마디 로파이 아이디어를 만들어줘.
멜로디, Am-F-C-G 코드, 베이스, 킥/스네어/하이햇을 별도 트랙으로 구성하고
80 BPM, 4/4, C:/session/lofi.mid에 저장해줘. 드럼은 채널 10을 써.
```

```text
midi_track_info로 lead.mid의 트랙을 확인하고 inspect_midi_notes를 끝까지 읽어줘.
음정과 리듬 동기를 참고해 뒤에 새로운 4마디를 작곡하고 코드 화성 트랙도 만들어줘.
원래 음표와 새 음표를 compose_midi에 전달해 새 파일로 저장해.
```

위 요청은 Codex가 실제 노트를 읽고 새 음표를 작곡합니다. 단순 복제 확장은 `transform_midi_notes(repeat_count=1)`을 사용합니다. 원본 controller는 원래 tick에 보존되며 반복되는 것은 노트뿐입니다. 프레이즈 복사 위치는 `repeat_start_beat`로 지정할 수 있습니다.

```text
lead.mid의 지정 트랙만 12반음 올리고 0.25박 그리드로 퀀타이즈해.
벨로시티 ±5 humanize, seed 42로 새 파일에 저장해.
```

```text
transcribe_audio_midi로 C:/session/piano.wav를 C:/session/piano-notes.mid로 채보해.
검출한 노트를 조회해서 오류 가능성을 알려줘. 아직 Cubase로 가져오지는 마.
```

## 구조화된 생성 예시

```json
{
  "output_midi":"C:/session/idea.mid", "tempo_bpm":100,
  "tracks":[
    {"name":"Chords","channel":1,"notes":[
      {"beat":0,"duration":4,"pitches":[57,60,64],"velocity":75}]},
    {"name":"Bass","channel":2,"notes":[
      {"beat":0,"duration":1,"pitch":33,"velocity":95}]},
    {"name":"Drums","channel":10,"notes":[
      {"beat":0,"duration":0.25,"pitch":36,"velocity":110}]}
  ]
}
```

`beat`는 파일 시작 기준 0부터 시작하는 4분음표 단위, `duration`도 같은 단위입니다. 채널은 1~16, pitch/program은 0~127, velocity는 1~127입니다. 드럼 음색과 악기는 Cubase에서 라우팅해야 합니다. 생성은 고정 템포/박자이며, 기존 파일 변형은 원래 템포맵과 다른 트랙을 보존합니다. 한 작업의 노트 한도는 50,000개입니다.

## 오디오 채보 선택 설치

Windows Python 3.11 가상환경 기준:

```powershell
cd C:\CubaseMixAI
& .\.venv\Scripts\python.exe -m pip install -e ".[transcription]"
```

Basic Pitch와 모델 실행 의존성이 추가됩니다. 기본 MCP 설치는 이 패키지 없이도 작동합니다. 입력은 최대 5분 mono/stereo WAV이며, 분리된 유음정 악기 중심입니다. 완성 믹스의 악기별 분리나 드럼 채보를 제공하지 않습니다. 채보 파일은 120 BPM 시간맵으로 초 단위 위치를 보존하며 원곡 BPM·마디를 자동 추정하지 않습니다. 실제 음악의 누락/오검출은 직접 확인해야 합니다.

기본 생성·편집 도구 검증은 합성 MIDI 기준입니다. 채보 어댑터는 모의 모델로 입출력/시간 변환을 검증했으며, 이 환경에서 Basic Pitch 모델을 설치해 실제 추론한 것은 아닙니다.

## 업데이트

최신 코드를 받고 `python -m pip install -e .` 후 Codex를 재시작하세요. MCP는 총 55개 도구입니다. 이번 추가에는 MIDI Remote 드라이버 교체가 필요 없습니다. `remote_import_midi` 제출 후 Cubase에서 위치·템포 가져오기 옵션·악기 연결·중복 노트를 확인하세요.
