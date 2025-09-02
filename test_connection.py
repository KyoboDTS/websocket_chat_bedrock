#!/usr/bin/env python3
"""
WebSocket 연결 테스트 스크립트
"""

import asyncio
import json
import websockets
import boto3

async def test_connection():
    """WebSocket 연결 테스트"""
    # API Gateway 정보 조회
    apig2_client = boto3.client("apigatewayv2")
    stack_name = "python-example-code-apigateway-websocket-chat-bedrock"
    
    # API 찾기
    api_id = None
    api_endpoint = None
    
    paginator = apig2_client.get_paginator("get_apis")
    for page in paginator.paginate():
        for item in page["Items"]:
            if item["Name"] == stack_name:
                api_id = item["ApiId"]
                api_endpoint = item["ApiEndpoint"]
                break
        if api_id:
            break
    
    if not api_id:
        print("API를 찾을 수 없습니다. 먼저 'demo'를 실행하세요.")
        return
    
    uri = f"{api_endpoint}/test"
    print(f"연결 테스트: {uri}")
    
    try:
        # 연결 테스트
        async with websockets.connect(f"{uri}?name=TestUser") as websocket:
            print("✅ 연결 성공!")
            
            # 메시지 전송 테스트
            test_message = {"action": "sendmessage", "msg": "안녕하세요, AI!"}
            await websocket.send(json.dumps(test_message))
            print(f"📤 메시지 전송: {test_message['msg']}")
            
            # 응답 대기 (최대 10초)
            try:
                response = await asyncio.wait_for(websocket.recv(), timeout=10.0)
                print(f"📥 응답 수신: {response}")
            except asyncio.TimeoutError:
                print("⏰ 응답 대기 시간 초과")
                
    except Exception as e:
        print(f"❌ 연결 실패: {e}")

if __name__ == "__main__":
    asyncio.run(test_connection())