# Amazon Bedrock WebSocket 실시간 AI 채팅

> 🤖 **AI-Enhanced Development**: 이 프로젝트는 AI를 활용한 바이브 코딩(Vibe Coding)을 통해 개발되었습니다.

Amazon API Gateway WebSocket, AWS Lambda, Amazon Bedrock을 활용한 실시간 AI 채팅 애플리케이션입니다. 실시간 스트리밍의 핵심 개념인 **연결 관리**, **백프레셔 제어**, **순서 보장**을 구현하여 자연스러운 대화 경험을 제공합니다.

## 📋 목차

- [개요](#개요)
- [아키텍처](#아키텍처)
- [주요 기능](#주요-기능)
- [사전 요구사항](#사전-요구사항)
- [설치 및 배포](#설치-및-배포)
- [사용법](#사용법)
- [프로젝트 구조](#프로젝트-구조)
- [환경 변수](#환경-변수)
- [트러블슈팅](#트러블슈팅)
- [기여하기](#기여하기)
- [라이선스](#라이선스)

## 🎯 개요

실시간 AI 경험에서 중요한 것은 단순히 모델이 얼마나 빨리 답을 내놓느냐가 아닙니다. 사용자가 체감하는 품질은 **"정답이 만들어지는 과정을 얼마나 자연스럽게 보여주느냐"**에서 더 크게 드러납니다.

이 프로젝트는 AWS 공식 예제를 기반으로 하여 Amazon Bedrock과 WebSocket을 통한 실시간 AI 스트리밍을 구현합니다.

### 원본 소스

이 프로젝트는 [AWS SDK 공식 예제](https://github.com/awsdocs/aws-doc-sdk-examples/tree/main/python/cross_service/apigateway_websocket_chat)를 포크하여 Amazon Bedrock 통합 및 실시간 스트리밍 기능을 추가한 버전입니다.

## 🏗️ 아키텍처

```
┌─────────────────┐    WebSocket     ┌─────────────────┐
│   Frontend      │◄────────────────►│  API Gateway    │
│   (Browser)     │                  │   WebSocket     │
└─────────────────┘                  └─────────────────┘
                                              │
                                              ▼
                                     ┌─────────────────┐
                                     │     Lambda      │
                                     │   (Streaming    │
                                     │   Controller)   │
                                     └─────────────────┘
                                              │
                        ┌─────────────────────┼─────────────────────┐
                        ▼                     ▼                     ▼
               ┌─────────────────┐   ┌─────────────────┐   ┌─────────────────┐
               │   DynamoDB      │   │   DynamoDB      │   │  Amazon Bedrock │
               │  (Connections)  │   │   (Sessions)    │   │   (AI Model)    │
               └─────────────────┘   └─────────────────┘   └─────────────────┘
```

### 핵심 구성 요소

- **API Gateway WebSocket**: 실시간 연결 관리 및 세션 유지
- **Lambda**: 토큰 스트림 조율 및 백프레셔 제어
- **Bedrock**: AI 응답 생성 (Nova Lite 모델)
- **DynamoDB**: 연결 정보 및 대화 히스토리 저장

## ✨ 주요 기능

### 🔄 실시간 스트리밍
- **TTFB 최적화**: 첫 토큰 1-1.5초 내 전달
- **자연스러운 타이핑**: 청크 단위 스트리밍으로 실제 타이핑 느낌 구현
- **순서 보장**: 네트워크 지연에도 메시지 순서 유지

### 💬 세션 관리
- **대화 맥락 유지**: 이전 대화 내용을 기억하는 컨텍스트 관리
- **다중 세션**: 사용자별 여러 대화 세션 동시 관리
- **자동 제목 생성**: 첫 메시지 기반 세션 제목 자동 생성

### 🛡️ 안정성
- **연결 복구**: 네트워크 중단 시 자동 재연결
- **유령 연결 방지**: TTL을 통한 끊어진 연결 자동 정리
- **백프레셔 제어**: 서버-클라이언트 간 속도 차이 조율

## 📋 사전 요구사항

- **AWS 계정** 및 적절한 권한
- **Python 3.8.5** 이상
- **AWS CLI** 설정 완료
- **Amazon Bedrock** 모델 액세스 권한 (Nova Lite 모델)

### AWS 권한 요구사항

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "dynamodb:*",
        "lambda:*",
        "apigateway:*",
        "iam:*",
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream"
      ],
      "Resource": "*"
    }
  ]
}
```

## 🚀 설치 및 배포

### 1. 자동 배포 (권장)

```bash
# 의존성 설치
pip install -r requirements_bedrock.txt

# CloudFormation 스택 배포
python websocket_chat_bedrock.py deploy

# API 생성 및 배포
python websocket_chat_bedrock.py demo

# 채팅 테스트 (선택사항)
python websocket_chat_bedrock.py chat
```

### 2. 수동 배포

상세한 수동 배포 과정은 [WebSocket_HandsOn.md](./WebSocket_HandsOn.md)를 참조하세요.

### 3. 리소스 정리

```bash
# 전체 리소스 삭제
python websocket_chat_bedrock.py destroy
```

## 💻 사용법

### 웹 애플리케이션 실행

```bash
# frontend 디렉토리로 이동
cd frontend

# 로컬 서버 시작
python -m http.server 8000
```

### 브라우저에서 접속

1. `http://localhost:8000` 접속
2. WebSocket URL 입력: `wss://your-api-id.execute-api.region.amazonaws.com/test`
3. 사용자명 입력 후 "세션 로드" 클릭
4. AI와 실시간 채팅 시작!

## 📁 프로젝트 구조

```
apigateway_websocket_chat/
├── frontend/                    # 웹 프론트엔드
│   ├── index.html              # 메인 HTML 파일
│   ├── app.js                  # WebSocket 클라이언트 로직
│   └── style.css               # 스타일시트
├── lambda_chat_bedrock.py      # Lambda 함수 (Bedrock 통합)
├── websocket_chat_bedrock.py   # 배포 스크립트
├── setup_bedrock.yaml         # CloudFormation 템플릿
├── requirements_bedrock.txt    # Python 의존성
├── WebSocket_HandsOn.md       # 상세 핸즈온 가이드
├── deploy_frontend.py         # 프론트엔드 배포 스크립트
├── test_connection.py         # 연결 테스트 스크립트
└── README.md                  # 이 파일
```

## ⚙️ 환경 변수

Lambda 함수에서 사용하는 주요 환경 변수:

| 변수명 | 기본값 | 설명 |
|--------|--------|------|
| `BEDROCK_MODEL_ID` | `apac.amazon.nova-lite-v1:0` | 사용할 Bedrock 모델 ID |
| `BEDROCK_MAX_TOKENS` | `2000` | 최대 토큰 수 |
| `BEDROCK_TEMPERATURE` | `0.7` | 창의성 조절 (0.1-1.0) |
| `STREAMING_CHUNK_SIZE` | `1` | 청크당 문자 수 |
| `STREAMING_CHUNK_DELAY` | `0.01` | 청크 간 지연 시간(초) |

### 스트리밍 품질 조정

```bash
# 더 자연스러운 타이핑 느낌
aws lambda update-function-configuration \
    --function-name bedrock-websocket-chat \
    --environment 'Variables={STREAMING_CHUNK_SIZE=3,STREAMING_CHUNK_DELAY=0.02}'
```

## 🔧 트러블슈팅

### 일반적인 문제

| 문제 | 원인 | 해결방법 |
|------|------|----------|
| 연결 실패 (403) | IAM 권한 부족 | Lambda 역할 권한 확인 |
| AI 응답 없음 | Bedrock 액세스 권한 | Nova Lite 모델 액세스 활성화 |
| 메시지 순서 뒤바뀜 | 네트워크 지연 | 청크 크기/지연 시간 조정 |
| 세션 데이터 손실 | DynamoDB 권한 | 테이블 읽기/쓰기 권한 확인 |

### 로그 확인

```bash
# Lambda 로그 확인
aws logs describe-log-groups --log-group-name-prefix /aws/lambda/bedrock-websocket-chat

# 실시간 로그 스트림
aws logs tail /aws/lambda/bedrock-websocket-chat --follow
```

## 🤝 기여하기

1. 이 저장소를 포크합니다
2. 기능 브랜치를 생성합니다 (`git checkout -b feature/amazing-feature`)
3. 변경사항을 커밋합니다 (`git commit -m 'Add amazing feature'`)
4. 브랜치에 푸시합니다 (`git push origin feature/amazing-feature`)
5. Pull Request를 생성합니다

### 개발 가이드라인

- **AI 바이브 코딩**: 이 프로젝트는 AI를 활용한 개발 방식을 채택합니다
- **코드 품질**: 가독성과 유지보수성을 중시합니다
- **문서화**: 모든 주요 기능에 대한 설명을 포함합니다

## 📄 라이선스

이 프로젝트는 Apache 2.0 라이선스 하에 배포됩니다. 자세한 내용은 [AWS SDK 예제 라이선스](https://github.com/awsdocs/aws-doc-sdk-examples/blob/main/LICENSE)를 참조하세요.

## 🔗 관련 링크

- [AWS SDK 공식 예제](https://github.com/awsdocs/aws-doc-sdk-examples/tree/main/python/cross_service/apigateway_websocket_chat)
- [Amazon Bedrock 문서](https://docs.aws.amazon.com/bedrock/)
- [API Gateway WebSocket 문서](https://docs.aws.amazon.com/apigateway/latest/developerguide/websocket-api.html)
- [상세 핸즈온 가이드](./WebSocket_HandsOn.md)

---

**Made with ❤️ and AI-powered development**