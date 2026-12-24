# ACE Music V1 Flash와 CubaseMixAI

[공식 API](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/afebd8e1a46378b3cf661849b1fb47bd37fe2d14/docs/API.md)를 사용하는 로컬 연결입니다. ACE의 코드나 가중치는 이 저장소에 포함되지 않습니다. [개인 포크 생성](https://github.com/ACE-Music/ACE-Music-V1-Flash/fork)은 선택 사항입니다. 원본 코드는 Apache 2.0이고 [Flash 가중치](https://huggingface.co/ACE-Music/ACE-Music-V1-Flash/blob/main/LICENSE)와 분리·채보 모델에는 각자의 조건이 적용됩니다.

## Windows에서 시작

1. [ACE 설치 안내](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/docs/INSTALL.md)에 따라 데스크톱 앱 또는 CLI를 설치합니다. 앱의 Model library에서 Stems와 To MIDI 모델을 각각 설치합니다. Flash 생성에는 Flash 모델이 필요합니다.
2. 앱을 열거나 CLI에서 `acemusic service start` 후 `acemusic ps`로 포트를 확인합니다. 기본값은 23765이고 다른 포트면 모든 도구에 같은 `port`를 지정합니다. 연결은 127.0.0.1의 23765~23784만 허용합니다.
3. CubaseMixAI가 설치된 폴더에서 아래 명령을 실행하고 Codex를 다시 엽니다. 기존 MCP 등록과 MIDI Remote 드라이버를 그대로 사용합니다.

```powershell
Set-Location C:\CubaseMixAI
git pull --ff-only
if ($LASTEXITCODE -ne 0) { throw "Git 업데이트 실패" }
& .\.venv\Scripts\python.exe -m pip install -e .
```

## Codex에 요청하기

> ace_status로 ACE 연결을 확인해. C:/session/reference.wav를 ace_separate_stems로 한 번만 등록해. 모델 선택이 필요하면 반환된 session_id로 사용 가능한 모델을 확인하고 htdemucs를 우선 사용해. ace_status에서 separation.status가 complete가 되면 ace_reference_analysis로 C:/session/ace-pass1 새 폴더에 전체 WAV와 스템, 분석 JSON을 저장해.

> 분리된 bass를 ace_transcribe로 채보해. ace_status의 separation.tools.midi에서 사용 가능한 모델을 확인하고 separation.job의 track과 status가 bass와 complete인지 확인해. ace_export로 C:/session/bass.mid에 저장해.

> 로컬 ACE Music Flash 모델을 사용해 내가 지정한 설명과 길이로 ace_generate를 한 번 호출해. 반환된 session_id를 ace_status로 조회하고 완료되면 ace_import_cubase로 C:/session/ace-take1.wav에 저장하고 Cubase 가져오기 창에 제출해.

| 도구 | 동작 |
|---|---|
| `ace_status` | 인수 없이 서비스 상태와 장치 확인. session_id가 있으면 곡·분리·채보 상태 조회 |
| `ace_generate` | caption, lyrics, duration(초), seed로 로컬 ACE에 작업 제출 |
| `ace_separate_stems` | input_wav(최대 300 MB)를 ACE 라이브러리에 추가하거나 기존 session_id 재사용 |
| `ace_transcribe` | mix 또는 분리한 stem과 설치된 model을 지정해 채보 요청 |
| `ace_export` | 새 .wav 또는 .mid로 저장. MIDI는 먼저 채보 완료 필요 |
| `ace_reference_analysis` | 새 폴더에 reference.wav, stems/reference/*.wav, analysis/ace.json 저장 |
| `ace_roughmix` | reference_dir과 기존 manifest_path로 볼륨 후보 계산 및 분리 스템 측정값 반환 |
| `ace_import_cubase` | 새 파일 저장 후 Windows Cubase 15 가져오기 창에 제출 |

생성, 분리, 채보는 각각 비동기 작업입니다. 제출 후 조회만 반복하고 실패·취소 시 원인을 확인합니다. 연결이 끊겼다면 ACE 라이브러리에서 기존 작업부터 확인합니다. ACE에 등록된 파일은 라이브러리에 남습니다. 이미 저장한 결과는 기존 remote_import_wav 또는 remote_import_midi로 가져옵니다. 가져온 위치와 악기 라우팅은 Cubase에서 확인합니다.

## 마스터를 유지하는 러프믹스

[러프믹스 설정](roughmix.md)의 reference_wav를 분석 폴더의 reference.wav로 지정하고, 현재 mix_wav와 각 트랙의 WAV·실제 ID를 준비합니다. ace_roughmix는 전체 레퍼런스로 기존 러프믹스 계산을 실행합니다. 분리된 스템 측정값은 Codex가 악기별 판단에 참고하며 트랙별 자동 매핑은 하지 않습니다. 분리 모델의 누출이나 ACE 내보내기 음량 보정으로 원본과 수치가 달라질 수 있습니다.

기존 roughmix_review → roughmix_propose → 승인·적용 → Cubase 재렌더 → roughmix_evaluate 순서로 진행합니다. Auto가 켜져 있으면 변경안이 자동 적용됩니다. 이 연결은 실제 Cubase 재생 오디오를 직접 캡처하지 않습니다.

모의 HTTP 서비스로 요청·응답 형식과 파일 처리 경로를 검증했습니다. 실제 ACE 모델 추론과 Windows Cubase 연결은 별도 확인이 필요합니다.
