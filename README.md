# 포켓로그

삼성 안드로이드 폰의 **알림**, **위치(5분마다)**, **통화**를 이 서버로 모아 비밀번호가 있는 대시보드에서 봅니다. 폰에는 **Sync Service** 앱을 설치하는 것이 기본 경로입니다. [MacroDroid](https://www.macrodroid.com/)로 같은 주소에 보내는 방법은 뒤에 대안으로 적어 두었습니다.

기록은 서버에만 저장됩니다. 토큰과 대시보드 비밀번호를 가진 사람만 넣고 볼 수 있습니다. 본인 휴대폰에만 설치하세요.

## 환경 변수

| 변수 | 필수 | 설명 |
| --- | --- | --- |
| `DASHBOARD_PASSWORD` | 예 | 대시보드 로그인 비밀번호 |
| `INGEST_TOKEN` | 예 | 폰이 헤더나 쿼리로 보낼 수집 토큰 |
| `SECRET_KEY` | 예 (Render) | 로그인 쿠키 서명. 바꾸면 기존 로그인이 풀립니다. 로컬에서 비우면 `data/secret_key`에 만들어 둡니다 |
| `DATABASE_URL` | Render에서 예 | Postgres 연결 문자열. 없으면 `data/phone_log.db` SQLite |
| `RETENTION_DAYS` | 아니오 | 이 일수가 지난 알림·위치·통화를 삭제. 기본 `90`. `0`이면 삭제하지 않음 |
| `TIMEZONE` | 아니오 | 시간대 없는 시각과 화면의 ‘오늘’. 기본 `Asia/Seoul` |
| `NOMINATIM_ENABLED` | 아니오 | 최근 위치 주소를 OpenStreetMap Nominatim으로 채움. 기본 `true` |
| `NOMINATIM_USER_AGENT` | 아니오 | Nominatim에 보내는 User-Agent |
| `SECURE_COOKIES` | 아니오 | `true`면 로그인 쿠키에 Secure. Render Blueprint는 `true` |
| `PORT` | Render가 설정 | HTTP 포트. 로컬 기본값은 실행 명령에서 정합니다 |

비밀 값은 저장소에 넣지 마세요. `.env.example`을 복사해 로컬 `.env`로 씁니다. `.env`는 git에 올라가지 않습니다.

## 로컬 실행

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
```

`.env`의 `DASHBOARD_PASSWORD`, `INGEST_TOKEN`, `SECRET_KEY`를 본인 값으로 바꿉니다.

```bash
set -a && source .env && set +a
gunicorn --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 4 wsgi:app
```

브라우저에서 `http://127.0.0.1:8000` 을 열고 비밀번호로 들어갑니다. 상태 확인은 `GET /health` 입니다.

테스트:

```bash
pytest
```

휴대폰의 MacroDroid는 `127.0.0.1`에 닿지 않습니다. 폰에서 보낼 때는 Render 주소나, 같은 와이파이의 컴퓨터 주소(`http://192.168.x.x:8000`)를 씁니다.

## 수집 주소

토큰은 헤더를 권장합니다. 쿼리에 넣으면 서버 로그에 토큰이 남을 수 있고, 토큰의 `+` `/` `=` 는 URL 인코딩이 필요합니다.

| 용도 | 메서드와 경로 |
| --- | --- |
| 알림 | `POST /api/notifications` |
| 위치 | `POST /api/locations` |
| 통화 | `POST /api/calls` |
| 화면 | `POST /api/screen` |

헤더:

```http
X-Ingest-Token: 여기에_토큰
Content-Type: application/json
```

같은 토큰을 `Authorization: Bearer 여기에_토큰` 또는 `?token=여기에_토큰` 으로 보내도 됩니다. JSON 본문 필드의 `token` 도 받습니다. 틀린 토큰은 `401`, 토큰이 서버에 없으면 `503` 입니다.

JSON과 `application/x-www-form-urlencoded` 를 받습니다. 알림 본문만 `text/plain` 으로 보내고 나머지 필드는 쿼리에 넣어도 됩니다. 필드가 빠져도 거절하지 않고, 시각을 읽지 못하면 서버가 받은 시각을 넣습니다. 이름 없는 매직 텍스트(`{last_loc_lat}`처럼 그대로 남은 문자열)는 빈 값으로 둡니다.

시각은 숫자(초 또는 밀리초 유닉스 시간), `2026-12-06 21:04:00`, ISO 8601 을 받습니다. 시간대가 없으면 `TIMEZONE`(기본 서울)으로 해석합니다.

### 알림 본문

```json
{
  "app": "카카오톡",
  "package": "com.kakao.talk",
  "title": "홍길동",
  "text": "도착했어",
  "big_text": "도착했어. 역 앞에서 기다릴게",
  "timestamp": "1710000000000"
}
```

| 서버 필드 | 받아 주는 이름 |
| --- | --- |
| 앱 이름 | `app`, `app_name`, `appName`, `application` |
| 패키지 | `package`, `package_name`, `packageName`, `pkg` |
| 제목 | `title`, `subject`, `notification_title` |
| 내용 | `text`, `body`, `message`, `content`, `notification`, `big_text`, `bigtext` 중 가장 긴 값 |
| 시각 | `timestamp`, `time`, `ts`, `datetime`, `not_timestamp` 등 |

성공하면 `201` 과 `{"ok": true, "id": 1}` 입니다.

한 번에 여러 건을 보낼 때는 본문을 배열로 두거나 `{"items": [ {...}, {...} ]}` 로 둡니다. 최대 100건입니다. 응답은 `{"ok": true, "ids": [1, 2], "inserted": 2, "skipped": 0}` 입니다. 각 항목의 `client_id`(또는 통화의 `call_log_id`)가 이미 있으면 그 줄은 다시 저장하지 않습니다. Sync Service가 재시도할 때 이 값으로 중복을 막습니다.

토큰 확인은 `GET /api/ping` 이고, 헤더는 수집과 같습니다. 맞으면 `{"ok": true, "service": "phone-log"}` 입니다.

알림 글에 큰따옴표나 줄바꿈이 있으면 JSON이 깨져 `400` 이 납니다. 그때는 콘텐츠 유형을 `text/plain` 으로 두고 본문에 알림 글만 넣으세요. `app`, `title`, `package`, `big_text`, `timestamp` 는 MacroDroid의 Query Params에 넣습니다. 서버가 본문을 내용으로 저장합니다.

### 위치 본문

```json
{
  "lat": "37.5665",
  "lng": "126.9780",
  "accuracy": "12",
  "battery": "76",
  "timestamp": "1733480000"
}
```

| 서버 필드 | 받아 주는 이름 |
| --- | --- |
| 위도 | `lat`, `latitude`, `gps_lat` |
| 경도 | `lng`, `lon`, `long`, `longitude` |
| 오차(미터) | `accuracy`, `acc`, `accuracy_m`, `location_accuracy` |
| 배터리 % | `battery`, `battery_pct`, `battery_percent`, `batt` (`85%` 도 됨) |
| 시각 | 알림과 같은 이름 |

좌표가 없어도 배터리와 시각은 저장합니다. 위도·경도가 범위를 벗어나면 좌표만 비웁니다.

### 통화 본문

```json
{
  "direction": "incoming",
  "number": "010-2345-6789",
  "name": "김민수",
  "duration": "186",
  "timestamp": "2026-12-06 19:10:00"
}
```

`direction` 은 `incoming`(수신), `outgoing`(발신), `missed`(부재중), `rejected`(거절), `answered`(연결), `ended`(종료) 입니다. `수신` `발신` `부재중` `거절` `연결` `종료` 와 `type`, `call_type`, `event` 같은 이름도 받습니다.

| 서버 필드 | 받아 주는 이름 |
| --- | --- |
| 유형 | `direction`, `type`, `call_type`, `status`, `event` |
| 번호 | `number`, `phone`, `phone_number`, `call_number` |
| 이름 | `name`, `contact`, `contact_name`, `call_name` |
| 통화 시간(초) | `duration`, `duration_seconds`, `seconds`, `call_duration`. `1:02`, `00:03:06`, `12.8` 도 됨 |
| 시각 | 알림과 같은 이름 |

한 통화가 수신 → 연결 → 종료처럼 여러 줄로 쌓입니다. 대시보드의 유형 필터로 가려 봅니다.

## curl로 확인

`.env`를 불러온 뒤:

```bash
BASE=http://127.0.0.1:8000

curl -sS -X POST "$BASE/api/notifications" \
  -H "X-Ingest-Token: $INGEST_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"app":"카카오톡","title":"홍길동","text":"도착했어","timestamp":"2026-12-06T20:00:00+09:00"}'

curl -sS -X POST "$BASE/api/locations" \
  -H "Authorization: Bearer $INGEST_TOKEN" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "lat=37.5665&lng=126.9780&accuracy=12&battery=76%"

curl -sS -X POST "$BASE/api/calls?token=$INGEST_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"direction":"missed","number":"010-3333-4444","name":"택배","duration":"0","timestamp":"2026-12-06 20:05:00"}'
```

각 응답이 `{"ok": true, "id": ...}` 이면 성공입니다. 대시보드를 새로고침하면 지도, 알림, 통화 기록에 보입니다.

## 대시보드

- **위치**: 최근 좌표(주황 점)와 선택한 날짜의 이동 경로(초록 선). 지도는 Leaflet과 OpenStreetMap이며 API 키가 필요 없습니다.
- **알림**: 최신순. 검색과 앱 필터.
- **통화 기록**: 날짜, 유형, 번호·이름 검색.
- **사용 시간**: 선택한 날의 사용과 미사용 막대, 합계, 밤에 가장 오래 폰을 안 만진 구간(추정 수면). 실제 수면이 아닙니다.
- 같은 장소의 연속 위치는 머무름으로 묶고, 최근 위치 카드에 머문 시간을 표시합니다. 로그인은 성공하면 1년 동안 유지되고, 로그아웃하면 끝납니다.
- 마지막 수신 시각과 배터리는 항상 위에 있습니다. 마지막 위치가 5분 간격으로 오면 8분 안이면 “연결됨”입니다.
- 30초마다 자동으로 다시 불러옵니다. 화면이 꺼져 있으면 멈춥니다.
- 최근 위치에 주소가 없으면 Nominatim으로 한 번 찾아 캐시합니다. 1초에 한 번만 요청하고, 실패하면 주소 없이 좌표만 보여 줍니다. `NOMINATIM_ENABLED=false` 로 끌 수 있습니다.

## Sync Service 앱

런처에 보이는 이름은 영어 **Sync Service** 이고, 패키지 이름은 `com.syncservice.app` 입니다. 아이콘은 파란색 동기화 표시입니다. 화면 안의 설명과 버튼은 한국어입니다.

앱이 하는 일:

- 알림 접근으로 새 알림의 앱 이름, 패키지, 제목, 본문, 시각을 `POST /api/notifications` 에 보냅니다. 이 앱 자신의 알림, 그룹 요약, 재생처럼 계속 떠 있는 ongoing 알림은 빼 둡니다.
- 포그라운드 서비스가 5분마다 현재 위치(Fused Location)와 배터리 %를 `POST /api/locations` 에 보냅니다. 알림 중요도는 낮게 두고, 재부팅 뒤에도 다시 켜집니다. 절전 모드에서도 최대한 깨우도록 정확한 알람을 같이 씁니다.
- 통화 기록에서 새 행(번호, 연락처 이름, 수신/발신/부재중/거절, 통화 시간, 시각)을 `POST /api/calls` 에 보냅니다. 통화가 끝나면 바로 읽고, WorkManager가 15분마다 한 번 더 확인합니다. 통화 기록 id로 같은 통화를 두 번 보내지 않습니다.
- 화면이 켜지거나 꺼질 때, 잠금이 풀릴 때 `POST /api/screen` 으로 시각을 보냅니다. 포그라운드 서비스와 15분 간격 확인이 `event`를 `ping`으로, `interactive`를 켜짐/꺼짐으로 보내서 빠진 구간을 메웁니다. 설정에 **화면 사용 기록** 스위치가 있습니다.
- 서버에 닿지 않으면 폰 안의 SQLite 대기열에 넣고, 네트워크가 돌아오면 지수 간격으로 다시 보냅니다. 한 요청에 여러 건을 묶어 보냅니다.

화면 본문 예:

```json
{"event": "screen_off", "timestamp": 1733480000000}
{"event": "ping", "interactive": false, "timestamp": 1733480900000}
```

`event`는 `screen_on`, `screen_off`, `user_present`, `ping` 입니다.

### 설치 (사이드로드)

1. `sync-service-debug.apk` 를 휴대폰으로 옮깁니다. USB, 메일, 클라우드 폴더 중 편한 방법을 쓰면 됩니다.
2. 설정 → 보안 및 개인정보 보호 → 더 보기 → **알 수 없는 앱 설치**(또는 앱별 ‘이 출처 허용’)에서, APK를 여는 앱(내 파일, 크롬 등)을 허용합니다. 삼성에서는 앱 정보 → 설치 알 수 없는 앱으로 보일 수 있습니다.
3. 파일 관리자에서 APK를 눌러 설치합니다. Play 스토어를 거치지 않는 디버그 서명입니다.
4. 홈 화면의 **Sync Service** 를 엽니다.

직접 빌드하려면 Android SDK 35와 JDK 17 이상이 필요합니다.

```bash
cd android
echo "sdk.dir=$ANDROID_HOME" > local.properties
./gradlew assembleDebug
```

결과 파일은 `android/app/build/outputs/apk/debug/app-debug.apk` 입니다.

### 처음 실행할 때

1. **서버 주소**에 배포된 주소만 넣습니다. 끝에 슬래시는 없어도 됩니다. 예: `https://phone-log-xxxx.onrender.com`
2. **수집 토큰**에 Render Environment의 `INGEST_TOKEN` 을 붙여 넣습니다. 대시보드 비밀번호가 아닙니다.
3. **연결 테스트**를 누릅니다. `연결됨` 이면 토큰과 주소가 맞습니다. `토큰이 맞지 않습니다` 면 토큰을 다시 복사합니다.
4. 전송 스위치 세 개(알림, 위치, 통화 기록)를 켠 뒤 **저장하고 시작**을 누릅니다. 통화 기록은 이 순간 이후의 통화만 올립니다.
5. 아래 버튼을 위에서부터 눌러 권한을 허용합니다. 허용되면 버튼 끝에 `허용됨`이 붙습니다.

| 버튼 | 시스템에서 허용할 것 |
| --- | --- |
| 알림 접근 허용 | 알림 접근 목록에서 Sync Service 켜기 |
| 알림 표시 허용 | 앱 알림 허용. 위치 서비스의 상단 알림에 필요합니다 |
| 위치 허용 | 정확한 위치, 앱 사용 중 허용 |
| 위치 항상 허용 | 앱 정보 → 권한 → 위치 → **항상 허용**. 안드로이드 11 이상은 이 화면으로 이동합니다 |
| 전화·통화기록·연락처 허용 | 전화, 통화 기록, 연락처. 이름은 연락처가 있어야 채워집니다 |
| 배터리 최적화 끄기 | 최적화하지 않음. 삼성은 여기에 더해 설정 → 배터리 → 백그라운드 사용 제한에서 Sync Service를 절전 예외(사용하지 않는 앱으로 전환 안 함)에 넣습니다 |
| 정확한 알람 허용 | 알람 및 리마인더 허용. 5분 간격이 잠자기 모드에서 밀리지 않게 합니다 |

상단에 “위치를 5분마다 전송하는 중” 알림이 남으면 위치 서비스가 살아 있는 것입니다. 화면 아래의 “대기 중인 전송”이 0으로 줄어들면 서버가 받은 것입니다. 대시보드를 새로고침해 확인합니다.

집 컴퓨터에서 시험할 때는 서버 주소에 `http://컴퓨터의내부IP:8000` 을 넣습니다. `127.0.0.1` 은 휴대폰 자신을 가리키므로 닿지 않습니다. 앱은 http 주소도 허용합니다. Render에 올린 뒤에는 https 주소를 씁니다.

### 앱이 쓰는 권한

`INTERNET`, `ACCESS_NETWORK_STATE`, `RECEIVE_BOOT_COMPLETED`, `WAKE_LOCK`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_LOCATION`, `ACCESS_COARSE_LOCATION`, `ACCESS_FINE_LOCATION`, `ACCESS_BACKGROUND_LOCATION`, `POST_NOTIFICATIONS`, `READ_CALL_LOG`, `READ_PHONE_STATE`, `READ_CONTACTS`, `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`, `SCHEDULE_EXACT_ALARM`, 그리고 알림 접근(`NotificationListenerService`).

## 대안: MacroDroid로 보내기

아래는 MacroDroid를 쓸 때의 권한과 매크로입니다. Sync Service를 설치했다면 이 절은 건너뛰어도 됩니다.

## 폰에서 허용할 권한

삼성의 메뉴 이름은 OS 버전에 따라 조금 다릅니다. MacroDroid 앱 정보와 ‘특별 접근’에서 아래를 모두 허용합니다.

1. **알림 접근**  
   설정 → 애플리케이션 → 특별 접근 → 알림 접근 허용(Notification access) → MacroDroid 켜기.  
   알림 매크로의 전제입니다. 안드로이드 15부터는 ‘향상된 알림’이 켜져 있으면 일회용 비밀번호 알림이 매크로에 안 넘어올 수 있습니다.
2. **위치: 항상 허용, 정확한 위치**  
   설정 → 위치 → 켜기. 앱 권한에서 MacroDroid → 항상 허용(Allow all the time)과 정확한 위치.  
   5분마다 화면이 꺼진 뒤에도 위치를 보내려면 ‘앱 사용 중에만’으로는 부족합니다.
3. **배터리 최적화 끄기**  
   설정 → 애플리케이션 → MacroDroid → 배터리 → 제한 없음.  
   설정 → 배터리 및 디바이스 케어 → 배터리 → 백그라운드 사용 제한 → 사용하지 않는 앱으로 전환하지 않을 앱(절전 예외)에 MacroDroid 추가.  
   설정 → 애플리케이션 → 특별 접근 → 배터리 사용량 최적화 → MacroDroid → 최적화하지 않음.
4. **알람 및 리마인더**  
   설정 → 애플리케이션 → 특별 접근 → 알람 및 리마인더 → MacroDroid 허용.  
   5분 간격이 잠자기 모드에서 늦어지지 않게 합니다.
5. **전화, 통화 기록, 연락처**  
   MacroDroid 앱 정보 → 권한에서 전화(READ_PHONE_STATE), 통화 기록(READ_CALL_LOG), 연락처를 허용합니다.  
   연락처가 있어야 `{call_name}`에 이름이 들어갑니다.
6. **MacroDroid 알림 허용**  
   MacroDroid 자체의 알림을 허용하고, MacroDroid 설정에서 포그라운드 서비스(상단 고정 알림)를 켜 둡니다. 삼성에서 이 알림을 끄면 매크로가 멈춥니다.

아래 매크로의 영어 메뉴 이름은 MacroDroid 위키 기준입니다. 앱 언어가 한국어면 같은 항목이 한국어로 보입니다. 매직 텍스트는 `{…}` 버튼을 눌러 고르는 편이 오타가 없습니다.

공통 HTTP 설정:

- 동작: HTTP Request
- Request method: POST
- Header Params: 이름 `X-Ingest-Token`, 값에 Render 또는 `.env`의 `INGEST_TOKEN`을 붙여 넣기
- Content Type: `application/json`
- Timeout: 60초 (기본 30초로 둬도 됩니다. 배포 직후 서버가 깨어나는 중이면 60초가 안전합니다)
- 원하면 Save HTTP return code에 정수 변수 `http_code`를 지정합니다. `201`이면 성공, `401`이면 토큰이 틀린 것입니다.

아래 URL의 `https://PHONE-LOG` 은 실제 서비스 주소로 바꿉니다. 예: `https://phone-log.onrender.com`

## 매크로 1 — 알림

1. MacroDroid에서 매크로를 추가하고 이름을 `알림 기록`으로 합니다.
2. 트리거 → Notifications → **Notification Received**.
3. 애플리케이션은 Any application. MacroDroid 자신은 제외합니다. 포그라운드 알림이 다시 이 매크로를 깨우면 기록이 쌓입니다.
4. 글 내용은 Any. 알림이 올 때만 켜고, 지워질 때는 켜지 않습니다. 음악처럼 같은 알림이 계속 갱신되면 Prevent multiple triggers를 켭니다.
5. 동작 → HTTP Request.
   - URL: `https://PHONE-LOG/api/notifications`
   - Content body:

```json
{
  "app": "{not_app_name}",
  "package": "{not_app_package}",
  "title": "{not_title}",
  "text": "{notification}",
  "big_text": "{not_text_big}",
  "timestamp": "{not_timestamp}"
}
```

`{not_timestamp}`는 알림이 뜬 시각의 유닉스 밀리초입니다. `{notification}`은 본문, `{not_text_big}`은 펼친 긴 본문입니다.

6. 매크로를 저장하고 켭니다. 카카오톡으로 테스트 메시지를 보내 대시보드 알림 탭에 보이는지 확인합니다.
7. 본문에 `"` 나 줄바꿈이 있어 `http_code`가 400이면, Content Type을 `text/plain`으로 바꾸고 본문에는 `{notification}`만 둡니다. Query Params에 `app={not_app_name}`, `package={not_app_package}`, `title={not_title}`, `big_text={not_text_big}`, `timestamp={not_timestamp}` 를 넣습니다.

## 매크로 2 — 위치, 5분마다

1. 매크로 이름: `위치 기록`.
2. 트리거 → Date/Time → **Regular Interval** → 5분.
3. 첫 동작 → Location → **Force Location Update**.
   - Block next actions until complete
   - Timeout 30초
4. 다음 동작 → HTTP Request.
   - URL: `https://PHONE-LOG/api/locations`
   - Content body:

```json
{
  "lat": "{last_loc_lat}",
  "lng": "{last_loc_long}",
  "accuracy": "{last_loc_accuracy}",
  "battery": "{battery}",
  "timestamp": "{system_time}"
}
```

경도 토큰은 `{last_loc_long}` 입니다. `{last_loc_lng}`가 아닙니다. `{system_time}`은 유닉스 초, `{battery}`는 퍼센트 숫자입니다. 위치 동작이 끝난 뒤에야 이 값이 방금 받은 좌표가 됩니다.

5. 저장 후, 화면을 끄고 5분 넘게 둬 봅니다. 대시보드의 마지막 수신이 “연결됨”으로 남고 경로에 점이 추가되면 됩니다. 점이 안 생기면 위치 권한(항상 허용)과 배터리 제한 없음을 다시 확인합니다.

## 매크로 3 — 통화

MacroDroid에는 통화 시간 매직 텍스트가 없습니다. 스톱워치로 재고, 거절과 부재중을 나누려고 문자열 변수 하나를 같이 씁니다.

준비:

1. MacroDroid → Variables → 문자열 변수 `call_state` 를 만듭니다. 처음 값은 `idle`.
2. 스톱워치 이름은 `call` 입니다. 아래 ‘연결’ 매크로가 처음 실행될 때 생깁니다.

각 매크로의 HTTP 헤더와 토큰은 알림 매크로와 같습니다. URL은 `https://PHONE-LOG/api/calls` 입니다.

### 3-1 수신

- 트리거: Call → **Call Incoming** → Any Number
- 동작 1: Variables → Set Variable → `call_state` = `ringing`
- 동작 2: HTTP Request 본문

```json
{
  "direction": "incoming",
  "number": "{call_number}",
  "name": "{call_name}",
  "timestamp": "{system_time}"
}
```

### 3-2 발신

- 트리거: Call → **Call Outgoing** → Any Number
- 동작 1: `call_state` = `outgoing`
- 동작 2: HTTP Request 본문

```json
{
  "direction": "outgoing",
  "number": "{call_number}",
  "name": "{call_name}",
  "timestamp": "{system_time}"
}
```

발신 전화는 상대가 받기 전에 **Call Active**가 바로 켜집니다. 그래서 ‘연결’ 시각과 통화 시간에는 벨이 울린 시간이 포함됩니다.

### 3-3 연결 (받음 / 통화 시작)

- 트리거: Call → **Call Active** → Any Number  
  받은 통화는 통화가 시작될 때, 건 통화는 거는 즉시 실행됩니다.
- 동작 1: `call_state` = `answered`
- 동작 2: Actions → Stopwatch → Reset and Restart, 이름 `call`
- 동작 3: HTTP Request 본문

```json
{
  "direction": "answered",
  "number": "{call_number}",
  "name": "{call_name}",
  "timestamp": "{system_time}"
}
```

### 3-4 부재중

- 트리거: Call → **Call Missed** → Any Number
- 동작 1: `call_state` = `missed`
- 동작 2: HTTP Request 본문

```json
{
  "direction": "missed",
  "number": "{call_number}",
  "name": "{call_name}",
  "timestamp": "{system_time}"
}
```

### 3-5 종료와 거절

MacroDroid에는 Call Rejected 트리거가 없습니다. **Call Ended**가 받은 통화가 끝날 때와 거절할 때 모두 실행되므로, `call_state`로 나눕니다. 트리거는 하나(Call Ended → Any Number)이고, 조건이 다른 동작 두 묶음입니다. MacroDroid에서는 매크로를 두 개로 나누는 편이 조건이 분명합니다.

**매크로 이름 `통화 종료`**

- 트리거: Call → **Call Ended** → Any Number
- 제약(Constraint): 변수 `call_state` 가 `answered` 또는 `outgoing`
- 동작 1: Stopwatch → Pause, 이름 `call`
- 동작 2: HTTP Request 본문

```json
{
  "direction": "ended",
  "number": "{call_number}",
  "name": "{call_name}",
  "duration": "{stopwatch=call}",
  "timestamp": "{system_time}"
}
```

`{stopwatch=call}`은 초 단위입니다. `1:02` 형태를 쓰려면 `{stopwatch_min_secs=call}` 을 `duration`에 넣습니다.

- 동작 3: `call_state` = `idle`

**매크로 이름 `통화 거절`**

- 트리거: Call → **Call Ended** → Any Number
- 제약: 변수 `call_state` 가 `ringing`
- 동작 1: HTTP Request 본문

```json
{
  "direction": "rejected",
  "number": "{call_number}",
  "name": "{call_name}",
  "timestamp": "{system_time}"
}
```

- 동작 2: `call_state` = `idle`

벨이 울리다 상대가 끊으면 부재중 매크로가 `missed`로 바꿉니다. 내가 거절하면 상태가 `ringing`인 채로 종료 트리거가 오므로 거절로 기록됩니다. 기기에 따라 부재중과 종료가 둘 다 오면 거절 줄이 하나 더 생길 수 있습니다. 그 줄이 거슬리면 `통화 거절` 매크로만 끄면 됩니다.

`{call_name}`이 비어 있으면 연락처에 없는 번호입니다. `{call_number}`와 `{call_name}`은 수신·발신·연결·종료·부재중 트리거에서만 채워집니다.

## Tasker

Tasker를 쓸 때도 주소, 헤더, JSON 본문은 같습니다. 알림은 Notification 프로필, 위치는 5분 간격과 Get Location 뒤의 HTTP Request, 통화는 Phone Ringing, Phone Offhook, Phone Idle, Missed Call 이벤트에 같은 본문을 넣으면 됩니다. 번호는 `%CNUM`, 이름은 `%CNAME`을 `number`와 `name`에 넣습니다.

## Render에 올리기

`render.yaml` 이 웹 서비스 `phone-log`와 Postgres `phone-log-db`를 싱가포르 리전에 만듭니다. 둘은 같은 리전이어야 내부 `DATABASE_URL`로 연결됩니다.

웹 플랜은 `0.5c-512mb` 입니다. 무료 웹 서비스는 15분 동안 요청이 없으면 잠들고, 다음 요청이 서버를 깨우는 데 시간이 걸려 5분마다 오는 위치 POST가 실패할 수 있습니다. Postgres 플랜은 `0.1c-256mb` 입니다. 무료 Postgres는 만든 뒤 30일이 지나면 만료되고, 유예 기간 뒤에는 데이터가 삭제됩니다. 플랜 이름은 Blueprint를 적용할 때 대시보드에서 바꿀 수 있습니다. 리전을 바꾸려면 웹과 데이터베이스를 둘 다 같은 값으로 바꿉니다.

1. 이 저장소를 GitHub 또는 Render가 연결하는 Git 호스트에 푸시합니다. (Origin 초안 저장소는 `publish-repo`로 이름을 정한 뒤 Render가 그 호스트를 지원하는지 확인합니다.)
2. [Render Dashboard](https://dashboard.render.com) → New → Blueprint → 이 저장소의 `render.yaml`.
3. 처음 만들 때 `DASHBOARD_PASSWORD`를 물어봅니다. 기억할 비밀번호를 넣습니다. `sync: false` 라서 이후 Blueprint 동기화는 이 값을 덮어쓰지 않습니다. 나중에 바꾸려면 서비스 Environment에서 직접 수정한 뒤 다시 배포합니다.
4. `INGEST_TOKEN`과 `SECRET_KEY`는 Render가 임의 값으로 만듭니다. 서비스 → Environment에서 `INGEST_TOKEN`을 복사해 MacroDroid 헤더에 넣습니다. 이 값을 채팅이나 저장소에 붙여 넣지 마세요.
5. `DATABASE_URL`은 Blueprint가 Postgres 내부 연결 문자열로 채웁니다.
6. 배포가 끝나면 `https://서비스이름.onrender.com/health` 가 `{"ok": true}` 를 반환합니다. `/` 에서 비밀번호로 로그인합니다.
7. 위 curl의 `BASE`를 그 주소로 바꿔 한 번씩 보낸 뒤 대시보드에서 확인합니다.

서버는 `0.0.0.0:$PORT`에 붙습니다. 헬스 체크 경로는 `/health` 입니다. 디스크는 배포마다 지워지므로 SQLite 파일을 Render 인스턴스에 두지 않고 Postgres를 씁니다.

보관 기간은 `RETENTION_DAYS`(기본 90)입니다. 서버가 켜질 때와 그 다음부터 한 시간마다, 이벤트 시각이 그보다 오래된 알림·위치·통화와 주소 캐시를 지웁니다.

## 주소 변환

최근 좌표 하나의 주소만 [Nominatim](https://nominatim.openstreetmap.org/)에 물어봅니다. 소수 넷째 자리(약 11m)로 묶어 캐시하고, 요청 간격은 1.1초입니다. 사용 정책상 대량 조회는 하지 마세요. 지도 타일도 OpenStreetMap이라 개인 사용량에 맞게 둡니다.
