#!/usr/bin/env python3
"""
S3 Static Web Hosting 배포/정리 스크립트
"""

import boto3
import json
import os
from botocore.exceptions import ClientError

def create_s3_bucket(bucket_name, region='ap-northeast-2'):
    """S3 버킷 생성 및 Static Web Hosting 설정"""
    s3_client = boto3.client('s3', region_name=region)
    
    try:
        # 버킷 생성
        if region == 'us-east-1':
            s3_client.create_bucket(Bucket=bucket_name)
        else:
            s3_client.create_bucket(
                Bucket=bucket_name,
                CreateBucketConfiguration={'LocationConstraint': region}
            )
        print(f"✅ S3 버킷 '{bucket_name}' 생성 완료")
        
        # Public Access Block 해제
        s3_client.delete_public_access_block(Bucket=bucket_name)
        
        # 버킷 정책 설정
        bucket_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "PublicReadGetObject",
                    "Effect": "Allow",
                    "Principal": "*",
                    "Action": "s3:GetObject",
                    "Resource": f"arn:aws:s3:::{bucket_name}/*"
                }
            ]
        }
        
        s3_client.put_bucket_policy(
            Bucket=bucket_name,
            Policy=json.dumps(bucket_policy)
        )
        print("✅ 버킷 정책 설정 완료")
        
        # Static Web Hosting 설정
        s3_client.put_bucket_website(
            Bucket=bucket_name,
            WebsiteConfiguration={
                'IndexDocument': {'Suffix': 'index.html'},
                'ErrorDocument': {'Key': 'index.html'}
            }
        )
        print("✅ Static Web Hosting 설정 완료")
        
        return f"http://{bucket_name}.s3-website.{region}.amazonaws.com"
        
    except ClientError as e:
        if e.response['Error']['Code'] == 'BucketAlreadyOwnedByYou':
            print(f"⚠️  버킷 '{bucket_name}'이 이미 존재합니다")
            return f"http://{bucket_name}.s3-website.{region}.amazonaws.com"
        else:
            print(f"❌ 버킷 생성 실패: {e}")
            return None

def upload_files(bucket_name, local_path='frontend'):
    """프론트엔드 파일들을 S3에 업로드"""
    s3_client = boto3.client('s3')
    
    files_to_upload = [
        ('index.html', 'text/html'),
        ('style.css', 'text/css'),
        ('app.js', 'application/javascript')
    ]
    
    for filename, content_type in files_to_upload:
        file_path = os.path.join(local_path, filename)
        if os.path.exists(file_path):
            try:
                s3_client.upload_file(
                    file_path, bucket_name, filename,
                    ExtraArgs={'ContentType': content_type}
                )
                print(f"✅ {filename} 업로드 완료")
            except ClientError as e:
                print(f"❌ {filename} 업로드 실패: {e}")
        else:
            print(f"⚠️  {filename} 파일을 찾을 수 없습니다")

def get_websocket_url():
    """API Gateway WebSocket URL 조회"""
    apig2_client = boto3.client("apigatewayv2")
    stack_name = "python-example-code-apigateway-websocket-chat-bedrock"
    
    try:
        paginator = apig2_client.get_paginator("get_apis")
        for page in paginator.paginate():
            for item in page["Items"]:
                if item["Name"] == stack_name:
                    return f"{item['ApiEndpoint']}/test"
        return None
    except ClientError:
        return None

def cleanup_s3_bucket(bucket_name):
    """S3 버킷과 모든 객체 삭제"""
    s3_client = boto3.client('s3')
    
    try:
        # 버킷 내 모든 객체 삭제
        response = s3_client.list_objects_v2(Bucket=bucket_name)
        if 'Contents' in response:
            objects = [{'Key': obj['Key']} for obj in response['Contents']]
            s3_client.delete_objects(
                Bucket=bucket_name,
                Delete={'Objects': objects}
            )
            print(f"✅ {len(objects)}개 파일 삭제 완료")
        
        # 버킷 삭제
        s3_client.delete_bucket(Bucket=bucket_name)
        print(f"✅ S3 버킷 '{bucket_name}' 삭제 완료")
        
    except ClientError as e:
        if e.response['Error']['Code'] == 'NoSuchBucket':
            print(f"⚠️  버킷 '{bucket_name}'이 존재하지 않습니다")
        else:
            print(f"❌ 버킷 삭제 실패: {e}")

def main():
    import argparse
    parser = argparse.ArgumentParser(description="프론트엔드 배포/정리")
    parser.add_argument("action", choices=["deploy", "cleanup"], help="배포 또는 정리")
    parser.add_argument("bucket_name", help="S3 버킷 이름")
    args = parser.parse_args()
    
    if args.action == "deploy":
        print("🚀 프론트엔드 배포 시작...")
        
        # S3 버킷 생성 및 설정
        website_url = create_s3_bucket(args.bucket_name)
        if not website_url:
            return
        
        # 파일 업로드
        upload_files(args.bucket_name)
        
        # WebSocket URL 조회
        ws_url = get_websocket_url()
        
        print("\n🎉 배포 완료!")
        print(f"📱 웹사이트 URL: {website_url}")
        if ws_url:
            print(f"🔌 WebSocket URL: {ws_url}")
            print("\n💡 사용법:")
            print("1. 웹사이트에 접속")
            print("2. WebSocket URL 입력")
            print("3. 사용자명 입력 후 연결")
            print("4. AI와 채팅 시작!")
        else:
            print("⚠️  WebSocket API를 찾을 수 없습니다. 먼저 'python websocket_chat_bedrock.py demo'를 실행하세요.")
    
    elif args.action == "cleanup":
        print("🧹 프론트엔드 정리 시작...")
        cleanup_s3_bucket(args.bucket_name)
        print("\n🎉 정리 완료!")

if __name__ == "__main__":
    main()