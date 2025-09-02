# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""
Bedrock AI WebSocket Chat Lambda Function

이 Lambda 함수는 WebSocket 기반 AI 채팅 애플리케이션의 백엔드를 담당합니다.

주요 기능:
- WebSocket 연결 관리 (연결/해제)
- Amazon Bedrock을 통한 AI 응답 생성 (스트리밍)
- DynamoDB를 통한 세션 및 메시지 저장
- 대화 히스토리를 고려한 컨텍스트 유지
- 자동 세션 제목 생성

지원하는 라우트:
- $connect: WebSocket 연결 설정
- $disconnect: WebSocket 연결 해제  
- sendmessage: 메시지 전송 및 내부 액션 처리
"""

import json
import logging
import os
from datetime import datetime
from typing import List, Dict, Optional, Any

import boto3
from botocore.exceptions import ClientError

# 로깅 설정
logger = logging.getLogger()
logger.setLevel(logging.INFO)


class WebSocketConnectionManager:
    """WebSocket 연결 관리 클래스"""
    
    def __init__(self, table):
        self.table = table
    
    def add_connection(self, connection_id: str, user_name: str, session_id: Optional[str] = None) -> int:
        """
        새 WebSocket 연결을 DynamoDB에 저장
        
        Args:
            connection_id: WebSocket 연결 ID
            user_name: 사용자명
            session_id: 세션 ID (선택사항)
            
        Returns:
            HTTP 상태 코드
        """
        try:
            item = {"connection_id": connection_id, "user_name": user_name}
            if session_id:
                item["session_id"] = session_id
                
            self.table.put_item(Item=item)
            logger.info("연결 추가: %s (사용자: %s, 세션: %s)", connection_id, user_name, session_id)
            return 200
            
        except ClientError:
            logger.exception("연결 추가 실패: %s (사용자: %s)", connection_id, user_name)
            return 503
    
    def remove_connection(self, connection_id: str) -> int:
        """
        WebSocket 연결을 DynamoDB에서 제거
        
        Args:
            connection_id: WebSocket 연결 ID
            
        Returns:
            HTTP 상태 코드
        """
        try:
            self.table.delete_item(Key={"connection_id": connection_id})
            logger.info("연결 제거: %s", connection_id)
            return 200
            
        except ClientError:
            logger.exception("연결 제거 실패: %s", connection_id)
            return 503
    
    def get_connection_info(self, connection_id: str) -> Dict[str, Any]:
        """
        연결 정보 조회
        
        Args:
            connection_id: WebSocket 연결 ID
            
        Returns:
            연결 정보 딕셔너리
        """
        try:
            response = self.table.get_item(Key={"connection_id": connection_id})
            return response.get("Item", {})
        except ClientError:
            logger.exception("연결 정보 조회 실패: %s", connection_id)
            return {}


class SessionManager:
    """세션 및 메시지 관리 클래스"""
    
    def __init__(self, session_table):
        self.session_table = session_table
    
    def save_message(self, user_name: str, session_id: str, message: str, 
                    sender: str, title: Optional[str] = None) -> bool:
        """
        세션에 메시지 저장
        
        Args:
            user_name: 사용자명
            session_id: 세션 ID
            message: 메시지 내용
            sender: 발신자 (user/AI)
            title: 세션 제목 (첫 메시지인 경우)
            
        Returns:
            저장 성공 여부
        """
        try:
            # 기존 세션 데이터 조회
            response = self.session_table.get_item(
                Key={"user_name": user_name, "session_id": session_id}
            )
            
            if "Item" in response:
                messages = response["Item"].get("messages", [])
                existing_title = response["Item"].get("title")
            else:
                messages = []
                existing_title = None
            
            # 새 메시지 추가
            messages.append({
                "sender": sender,
                "message": message,
                "timestamp": datetime.utcnow().isoformat()
            })
            
            # 세션 데이터 구성
            item = {
                "user_name": user_name,
                "session_id": session_id,
                "messages": messages,
                "updated_at": datetime.utcnow().isoformat()
            }
            
            # 제목 처리 (기존 제목이 없고 새 제목이 제공된 경우만)
            if not existing_title and title:
                item["title"] = title
            elif existing_title:
                item["title"] = existing_title
                
            self.session_table.put_item(Item=item)
            logger.info("메시지 저장 완료: %s/%s", user_name, session_id)
            return True
            
        except ClientError as e:
            logger.exception("메시지 저장 실패: %s", str(e))
            return False
    
    def get_user_sessions(self, user_name: str) -> List[Dict[str, Any]]:
        """
        사용자의 모든 세션 조회
        
        Args:
            user_name: 사용자명
            
        Returns:
            세션 목록
        """
        try:
            from boto3.dynamodb.conditions import Key
            
            response = self.session_table.query(
                KeyConditionExpression=Key('user_name').eq(user_name),
                ProjectionExpression="session_id, updated_at, title"
            )
            
            sessions = response.get("Items", [])
            logger.info("세션 조회 완료: %s (%d개)", user_name, len(sessions))
            return sessions
            
        except ClientError as e:
            logger.exception("세션 조회 실패: %s", str(e))
            return []
    
    def get_session_messages(self, user_name: str, session_id: str) -> List[Dict[str, Any]]:
        """
        특정 세션의 메시지 조회
        
        Args:
            user_name: 사용자명
            session_id: 세션 ID
            
        Returns:
            메시지 목록
        """
        try:
            response = self.session_table.get_item(
                Key={"user_name": user_name, "session_id": session_id}
            )
            
            if "Item" in response:
                messages = response["Item"].get("messages", [])
                logger.info("메시지 조회 완료: %s/%s (%d개)", user_name, session_id, len(messages))
                return messages
            
            logger.info("세션을 찾을 수 없음: %s/%s", user_name, session_id)
            return []
            
        except ClientError as e:
            logger.exception("메시지 조회 실패: %s", str(e))
            return []


class BedrockAIService:
    """Amazon Bedrock AI 서비스 클래스"""
    
    def __init__(self, bedrock_client):
        self.bedrock_client = bedrock_client
        self.model_id = os.environ.get("BEDROCK_MODEL_ID", "apac.amazon.nova-lite-v1:0")
        
        # Bedrock 추론 설정 (환경 변수로 제어 가능)
        self.max_tokens = int(os.environ.get("BEDROCK_MAX_TOKENS", "2000"))
        self.temperature = float(os.environ.get("BEDROCK_TEMPERATURE", "0.7"))
        self.top_p = float(os.environ.get("BEDROCK_TOP_P", "0.9"))
        
        # 스트리밍 청크 설정
        self.chunk_size = int(os.environ.get("STREAMING_CHUNK_SIZE", "1"))  # 청크당 문자 수
        self.chunk_delay = float(os.environ.get("STREAMING_CHUNK_DELAY", "0.01"))  # 청크 간 지연(초)
    
    def generate_session_title(self, message: str) -> str:
        """
        첫 메시지를 기반으로 세션 제목 생성
        
        Args:
            message: 사용자의 첫 메시지
            
        Returns:
            생성된 세션 제목
        """
        try:
            body = json.dumps({
                "messages": [{
                    "role": "user",
                    "content": [{
                        "text": f"다음 메시지를 10자 이내로 요약해주세요: {message}"
                    }]
                }],
                "inferenceConfig": {
                    "max_new_tokens": 50,
                    "temperature": 0.3,
                    "top_p": 0.9
                }
            })
            
            response = self.bedrock_client.invoke_model(
                modelId=self.model_id,
                body=body,
                contentType="application/json"
            )
            
            response_body = json.loads(response['body'].read())
            title = response_body['output']['message']['content'][0]['text'].strip()
            return title[:30]  # 최대 30자로 제한
            
        except Exception as e:
            logger.exception("세션 제목 생성 실패: %s", str(e))
            # 폴백: 원본 메시지의 앞부분 사용
            return message[:20] + "..." if len(message) > 20 else message
    
    def stream_response(self, message: str, connection_id: str, 
                       apig_management_client, conversation_history: Optional[List[Dict]] = None) -> str:
        """
        Bedrock을 통한 스트리밍 AI 응답 생성
        
        Args:
            message: 사용자 메시지
            connection_id: WebSocket 연결 ID
            apig_management_client: API Gateway 관리 클라이언트
            conversation_history: 대화 히스토리 (선택사항)
            
        Returns:
            완성된 AI 응답 텍스트
        """
        try:
            # 상태 메시지 전송
            self._send_status_message(apig_management_client, connection_id, "AI가 생각 중입니다...")
            
            # 대화 히스토리 구성
            messages = self._build_conversation_messages(conversation_history, message)
            
            # Bedrock API 요청 본문 구성
            body = json.dumps({
                "messages": messages,
                "inferenceConfig": {
                    "max_new_tokens": self.max_tokens,
                    "temperature": self.temperature,
                    "top_p": self.top_p
                }
            })
            
            # 스트리밍 응답 처리
            return self._process_streaming_response(body, connection_id, apig_management_client)
            
        except Exception as e:
            logger.exception("Bedrock 스트리밍 응답 실패: %s", str(e))
            self._send_error_message(apig_management_client, connection_id, "AI 응답 생성에 실패했습니다.")
            return ""
    
    def _build_conversation_messages(self, conversation_history: Optional[List[Dict]], 
                                   current_message: str) -> List[Dict]:
        """대화 히스토리를 Bedrock API 형식으로 변환"""
        messages = []
        
        # 기존 대화 히스토리 추가
        if conversation_history:
            for msg in conversation_history:
                role = "user" if msg["sender"].lower() == "user" else "assistant"
                messages.append({
                    "role": role,
                    "content": [{"text": msg["message"]}]
                })
        
        # 현재 메시지 추가
        messages.append({
            "role": "user",
            "content": [{"text": current_message}]
        })
        
        return messages
    
    def _process_streaming_response(self, body: str, connection_id: str, 
                                  apig_management_client) -> str:
        """스트리밍 응답 처리"""
        import time
        
        # 스트리밍 응답 요청
        response = self.bedrock_client.invoke_model_with_response_stream(
            modelId=self.model_id,
            body=body,
            contentType="application/json"
        )
        
        # 스트리밍 시작 알림
        self._send_websocket_message(apig_management_client, connection_id, 
                                   {"type": "stream_start"})
        
        # AI 응답 수집 및 청크 단위 스트리밍
        ai_response = ""
        chunk_buffer = ""
        
        for event in response['body']:
            if 'chunk' in event:
                chunk_data = json.loads(event['chunk']['bytes'])
                if 'contentBlockDelta' in chunk_data:
                    delta_text = chunk_data['contentBlockDelta']['delta']['text']
                    ai_response += delta_text
                    chunk_buffer += delta_text
                    
                    # 설정된 청크 크기에 도달하면 전송
                    while len(chunk_buffer) >= self.chunk_size:
                        chunk_to_send = chunk_buffer[:self.chunk_size]
                        chunk_buffer = chunk_buffer[self.chunk_size:]
                        
                        # 텍스트 청크 전송
                        self._send_websocket_message(apig_management_client, connection_id,
                                                   {"type": "chunk", "text": chunk_to_send})
                        
                        # 청크 간 지연
                        if self.chunk_delay > 0:
                            time.sleep(self.chunk_delay)
        
        # 남은 버퍼 내용 전송
        if chunk_buffer:
            self._send_websocket_message(apig_management_client, connection_id,
                                       {"type": "chunk", "text": chunk_buffer})
        
        # 스트리밍 완료 알림
        self._send_websocket_message(apig_management_client, connection_id,
                                   {"type": "stream_end"})
        
        return ai_response
    
    def _send_status_message(self, apig_management_client, connection_id: str, message: str):
        """상태 메시지 전송"""
        self._send_websocket_message(apig_management_client, connection_id,
                                   {"type": "status", "message": message})
    
    def _send_error_message(self, apig_management_client, connection_id: str, message: str):
        """오류 메시지 전송"""
        try:
            self._send_websocket_message(apig_management_client, connection_id,
                                       {"type": "error", "message": message})
        except:
            pass  # 오류 메시지 전송 실패는 무시
    
    def _send_websocket_message(self, apig_management_client, connection_id: str, data: Dict):
        """WebSocket 메시지 전송"""
        message = json.dumps(data)
        apig_management_client.post_to_connection(
            Data=message.encode(), ConnectionId=connection_id
        )


class ChatMessageHandler:
    """채팅 메시지 처리 클래스"""
    
    def __init__(self, connection_manager: WebSocketConnectionManager, 
                 session_manager: SessionManager, ai_service: BedrockAIService):
        self.connection_manager = connection_manager
        self.session_manager = session_manager
        self.ai_service = ai_service
    
    def handle_user_message(self, connection_id: str, message_body: Dict, 
                          apig_management_client) -> int:
        """
        사용자 메시지 처리
        
        Args:
            connection_id: WebSocket 연결 ID
            message_body: 메시지 본문
            apig_management_client: API Gateway 관리 클라이언트
            
        Returns:
            HTTP 상태 코드
        """
        # 연결 정보 조회
        connection_info = self.connection_manager.get_connection_info(connection_id)
        user_name = connection_info.get("user_name", "guest")
        session_id = connection_info.get("session_id")
        
        user_message = message_body.get('msg', '')
        logger.info("메시지 수신: %s -> %s", user_name, user_message)
        
        if not user_message.strip():
            return 200
        
        try:
            # 세션 제목 생성 (첫 메시지인 경우)
            session_title = None
            if session_id:
                existing_messages = self.session_manager.get_session_messages(user_name, session_id)
                if not existing_messages:  # 첫 메시지
                    session_title = self.ai_service.generate_session_title(user_message)
                
                # 사용자 메시지 저장
                self.session_manager.save_message(user_name, session_id, user_message, "user", session_title)
            
            # AI 응답 생성 (대화 히스토리 포함)
            conversation_history = []
            if session_id:
                conversation_history = self.session_manager.get_session_messages(user_name, session_id)
            
            ai_response = self.ai_service.stream_response(
                user_message, connection_id, apig_management_client, conversation_history
            )
            
            # AI 응답 저장
            if ai_response and session_id:
                self.session_manager.save_message(user_name, session_id, ai_response, "AI")
                logger.info("AI 응답 저장 완료: %s", user_name)
            
            return 200
            
        except apig_management_client.exceptions.GoneException:
            logger.info("연결 종료됨, 테이블에서 제거: %s", connection_id)
            self.connection_manager.remove_connection(connection_id)
            return 410
            
        except Exception as e:
            logger.exception("메시지 처리 실패: %s", str(e))
            return 500
    
    def handle_get_sessions(self, connection_id: str, apig_management_client) -> int:
        """세션 목록 조회 처리"""
        try:
            connection_info = self.connection_manager.get_connection_info(connection_id)
            user_name = connection_info.get("user_name", "guest")
            
            sessions = self.session_manager.get_user_sessions(user_name)
            
            response_data = {"type": "sessions", "sessions": sessions}
            message = json.dumps(response_data)
            apig_management_client.post_to_connection(
                Data=message.encode(), ConnectionId=connection_id
            )
            
            logger.info("세션 목록 전송 완료: %s (%d개)", user_name, len(sessions))
            return 200
            
        except Exception as e:
            logger.exception("세션 조회 실패: %s", str(e))
            self._send_error_response(apig_management_client, connection_id, "세션 로드 실패")
            return 500
    
    def handle_get_messages(self, connection_id: str, session_id: str, 
                          apig_management_client) -> int:
        """세션 메시지 조회 처리"""
        try:
            connection_info = self.connection_manager.get_connection_info(connection_id)
            user_name = connection_info.get("user_name", "guest")
            
            messages = []
            if session_id:
                messages = self.session_manager.get_session_messages(user_name, session_id)
            
            response_data = {"type": "messages", "messages": messages}
            message = json.dumps(response_data)
            apig_management_client.post_to_connection(
                Data=message.encode(), ConnectionId=connection_id
            )
            
            logger.info("메시지 목록 전송 완료: %s/%s (%d개)", user_name, session_id, len(messages))
            return 200
            
        except Exception as e:
            logger.exception("메시지 조회 실패: %s", str(e))
            self._send_error_response(apig_management_client, connection_id, "메시지 로드 실패")
            return 500
    
    def _send_error_response(self, apig_management_client, connection_id: str, message: str):
        """오류 응답 전송"""
        try:
            error_data = {"type": "error", "message": message}
            error_message = json.dumps(error_data)
            apig_management_client.post_to_connection(
                Data=error_message.encode(), ConnectionId=connection_id
            )
        except:
            pass  # 오류 응답 전송 실패는 무시


def lambda_handler(event, context):
    """
    Lambda 핸들러 - WebSocket 이벤트 처리
    
    지원하는 라우트:
    - $connect: WebSocket 연결
    - $disconnect: WebSocket 연결 해제
    - sendmessage: 메시지 전송 및 내부 액션 처리
    """
    # 환경 변수 및 이벤트 정보 추출
    table_name = os.environ.get("table_name")
    session_table_name = os.environ.get("session_table_name")
    route_key = event.get("requestContext", {}).get("routeKey")
    connection_id = event.get("requestContext", {}).get("connectionId")
    
    # 필수 정보 검증
    if not all([table_name, route_key, connection_id]):
        logger.error("필수 정보 누락: table_name=%s, route_key=%s, connection_id=%s", 
                    table_name, route_key, connection_id)
        return {"statusCode": 400}
    
    # AWS 서비스 클라이언트 초기화
    dynamodb = boto3.resource("dynamodb")
    connection_table = dynamodb.Table(table_name)
    session_table = dynamodb.Table(session_table_name) if session_table_name else None
    bedrock_client = boto3.client("bedrock-runtime")
    
    # 서비스 클래스 초기화
    connection_manager = WebSocketConnectionManager(connection_table)
    session_manager = SessionManager(session_table) if session_table else None
    ai_service = BedrockAIService(bedrock_client)
    message_handler = ChatMessageHandler(connection_manager, session_manager, ai_service)
    
    # 라우트별 처리
    if route_key == "$connect":
        return handle_connect_route(event, connection_manager)
    
    elif route_key == "$disconnect":
        return handle_disconnect_route(connection_id, connection_manager)
    
    elif route_key == "sendmessage":
        return handle_sendmessage_route(event, connection_id, message_handler)
    
    else:
        logger.warning("지원하지 않는 라우트: %s", route_key)
        return {"statusCode": 404}


def handle_connect_route(event, connection_manager: WebSocketConnectionManager) -> Dict[str, int]:
    """WebSocket 연결 라우트 처리"""
    query_params = event.get("queryStringParameters") or {}
    user_name = query_params.get("name", "guest")
    session_id = query_params.get("session_id")
    connection_id = event.get("requestContext", {}).get("connectionId")
    
    status_code = connection_manager.add_connection(connection_id, user_name, session_id)
    return {"statusCode": status_code}


def handle_disconnect_route(connection_id: str, connection_manager: WebSocketConnectionManager) -> Dict[str, int]:
    """WebSocket 연결 해제 라우트 처리"""
    status_code = connection_manager.remove_connection(connection_id)
    return {"statusCode": status_code}


def handle_sendmessage_route(event, connection_id: str, message_handler: ChatMessageHandler) -> Dict[str, int]:
    """메시지 전송 라우트 처리"""
    # 요청 본문 파싱
    body = event.get("body", '{"msg": ""}')
    try:
        message_body = json.loads(body)
    except json.JSONDecodeError:
        logger.error("잘못된 JSON 형식: %s", body)
        return {"statusCode": 400}
    
    # API Gateway 관리 클라이언트 초기화
    domain = event.get("requestContext", {}).get("domainName")
    stage = event.get("requestContext", {}).get("stage")
    
    if not domain or not stage:
        logger.error("도메인 또는 스테이지 정보 누락: domain=%s, stage=%s", domain, stage)
        return {"statusCode": 400}
    
    apig_management_client = boto3.client(
        "apigatewaymanagementapi", 
        endpoint_url=f"https://{domain}/{stage}"
    )
    
    # 내부 액션 처리
    internal_action = message_body.get("internal_action")
    
    if internal_action == "getsessions":
        status_code = message_handler.handle_get_sessions(connection_id, apig_management_client)
    elif internal_action == "getmessages":
        session_id = message_body.get("session_id")
        status_code = message_handler.handle_get_messages(connection_id, session_id, apig_management_client)
    else:
        # 일반 메시지 처리
        status_code = message_handler.handle_user_message(connection_id, message_body, apig_management_client)
    
    return {"statusCode": status_code}