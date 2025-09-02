# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""
Bedrock 통합 WebSocket 채팅 애플리케이션
"""

import argparse
import asyncio
import io
import json
import logging
import zipfile

import boto3
import websockets
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class ApiGatewayWebsocket:
    """Amazon API Gateway websocket functions."""

    def __init__(self, api_name, apig2_client):
        self.apig2_client = apig2_client
        self.api_name = api_name
        self.api_id = None
        self.api_endpoint = None
        self.api_arn = None
        self.stage = None

    permission_policy_suffix = "manage-connections"

    def create_api(self, route_selection):
        """websocket API 생성"""
        try:
            response = self.apig2_client.create_api(
                Name=self.api_name,
                ProtocolType="WEBSOCKET",
                RouteSelectionExpression=route_selection,
            )
            self.api_id = response["ApiId"]
            self.api_endpoint = response["ApiEndpoint"]
            logger.info("Created websocket API %s with ID %s.", self.api_name, self.api_id)
        except ClientError:
            logger.exception("Couldn't create websocket API %s.", self.api_name)
            raise
        else:
            return self.api_id

    def add_connection_permissions(self, account, lambda_role_name, iam_resource):
        """연결 권한 추가"""
        self.api_arn = (
            f"arn:aws:execute-api:{self.apig2_client.meta.region_name}:"
            f"{account}:{self.api_id}/*"
        )
        policy = None
        try:
            policy = iam_resource.create_policy(
                PolicyName=f"{lambda_role_name}-{self.permission_policy_suffix}",
                PolicyDocument=json.dumps({
                    "Version": "2012-10-17",
                    "Statement": [{
                        "Effect": "Allow",
                        "Action": ["execute-api:ManageConnections"],
                        "Resource": self.api_arn,
                    }],
                }),
            )
            policy.attach_role(RoleName=lambda_role_name)
            logger.info("Created and attached policy %s to Lambda role.", policy.policy_name)
        except ClientError:
            if policy is not None:
                policy.delete()
            logger.exception("Couldn't create or attach policy to Lambda role %s.", lambda_role_name)
            raise

    def remove_connection_permissions(self, lambda_role):
        """연결 권한 제거"""
        policy_name = f"{lambda_role.name}-{self.permission_policy_suffix}"
        try:
            for policy in lambda_role.attached_policies.all():
                if policy.policy_name == policy_name:
                    lambda_role.detach_policy(PolicyArn=policy.arn)
                    policy.delete()
                    break
            logger.info("Detached and deleted connection policy %s.", policy_name)
        except ClientError:
            logger.exception("Couldn't detach or delete connection policy %s.", policy_name)
            raise

    def add_route_and_integration(self, route_name, lambda_func, lambda_client):
        """라우트 및 통합 추가"""
        integration_uri = (
            f"arn:aws:apigateway:{self.apig2_client.meta.region_name}:lambda:"
            f'path/2015-03-31/functions/{lambda_func["FunctionArn"]}/invocations'
        )
        
        # 통합 생성
        response = self.apig2_client.create_integration(
            ApiId=self.api_id,
            IntegrationType="AWS_PROXY",
            IntegrationMethod="POST",
            IntegrationUri=integration_uri,
        )
        integration_id = response["IntegrationId"]

        # 라우트 생성
        target = f"integrations/{integration_id}"
        response = self.apig2_client.create_route(
            ApiId=self.api_id, RouteKey=route_name, Target=target
        )
        route_id = response["RouteId"]

        # Lambda 권한 추가
        source_arn = f"{self.api_arn}/{route_name}"
        alpha_route = route_name[1:] if route_name[0] == "$" else route_name
        lambda_client.add_permission(
            FunctionName=lambda_func["FunctionName"],
            StatementId=f"{self.api_name}-{alpha_route}-invoke",
            Action="lambda:InvokeFunction",
            Principal="apigateway.amazonaws.com",
            SourceArn=source_arn,
        )

        return route_id

    def deploy_api(self, stage):
        """API 배포"""
        self.apig2_client.create_stage(
            ApiId=self.api_id, AutoDeploy=True, StageName=stage
        )
        self.stage = stage
        logger.info("Created and deployed stage %s.", stage)
        return f"{self.api_endpoint}/{self.stage}"

    def get_websocket_api_info(self):
        """websocket API 정보 조회"""
        self.api_id = None
        paginator = self.apig2_client.get_paginator("get_apis")
        for page in paginator.paginate():
            for item in page["Items"]:
                if item["Name"] == self.api_name:
                    self.api_id = item["ApiId"]
                    self.api_endpoint = item["ApiEndpoint"]
                    return self.api_id, self.api_endpoint
        raise ValueError

    def delete_api(self):
        """API 삭제"""
        api_id, _ = self.get_websocket_api_info()
        self.apig2_client.delete_api(ApiId=api_id)
        logger.info("Deleted API %s.", api_id)


def deploy(stack_name, cf_resource):
    """CloudFormation 스택 배포"""
    print(f"Creating and deploying stack {stack_name}.")
    with open("setup_bedrock.yaml") as setup_file:
        setup_template = setup_file.read()
    stack = cf_resource.create_stack(
        StackName=stack_name,
        TemplateBody=setup_template,
        Capabilities=["CAPABILITY_NAMED_IAM"],
    )
    print("Waiting for stack to deploy. This typically takes about 1 minute.")
    waiter = cf_resource.meta.client.get_waiter("stack_create_complete")
    waiter.wait(StackName=stack.name)
    stack.load()
    print(f"Stack status: {stack.stack_status}")
    print("Created resources:")
    for resource in stack.resource_summaries.all():
        print(f"\t{resource.resource_type}, {resource.physical_resource_id}")


def usage_demo(sock_gateway, account, lambda_role_name, iam_resource, lambda_function_name, lambda_client):
    """사용법 데모"""
    lambda_file_name = "lambda_chat_bedrock.py"
    print(f"Updating Lambda function {lambda_function_name} with {lambda_file_name}.")
    
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zipped:
        zipped.write(lambda_file_name)
    buffer.seek(0)
    
    lambda_func = lambda_client.update_function_code(
        FunctionName=lambda_function_name, ZipFile=buffer.read()
    )

    print(f"Creating websocket chat API {sock_gateway.api_name}.")
    sock_gateway.create_api("$request.body.action")

    print("Adding connection permissions.")
    sock_gateway.add_connection_permissions(account, lambda_role_name, iam_resource)

    print("Adding routes and integrations.")
    for route in ["$connect", "$disconnect", "sendmessage"]:
        sock_gateway.add_route_and_integration(route, lambda_func, lambda_client)

    print("Deploying API to stage test.")
    chat_uri = sock_gateway.deploy_api("test")

    print("Bedrock AI 채팅 애플리케이션이 준비되었습니다!")
    print(f"Chat URI: {chat_uri}")
    print("메시지 형식:")
    print('{"action": "sendmessage", "msg": "안녕하세요!"}')


async def chat_demo(uri):
    """채팅 데모"""
    async def receiver(name):
        async with websockets.connect(f"{uri}?name={name}") as socket:
            print(f"> Connected to {uri}. Hello, {name}!")
            msg = ""
            while "Bye" not in msg:
                msg = await socket.recv()
                print(f"> {name} got message: {msg}")

    async def sender(name):
        async with websockets.connect(f"{uri}?name={name}") as socket:
            for msg in ("안녕하세요!", "AI와 대화해보세요", "Bye!"):
                await asyncio.sleep(2)
                print(f"< {name}: {msg}")
                await socket.send(json.dumps({"action": "sendmessage", "msg": msg}))

    await asyncio.gather(
        *(receiver(user) for user in ("User1", "User2")), sender("TestUser")
    )


def destroy(sock_gateway, lambda_role_name, iam_resource, stack, cf_resource):
    """리소스 정리"""
    print(f"Deleting websocket API {sock_gateway.api_name}.")
    sock_gateway.remove_connection_permissions(iam_resource.Role(lambda_role_name))
    sock_gateway.delete_api()

    print(f"Deleting stack {stack.name}.")
    stack.delete()
    print("Waiting for stack removal.")
    waiter = cf_resource.meta.client.get_waiter("stack_delete_complete")
    waiter.wait(StackName=stack.name)
    print("Stack delete complete.")


def main():
    parser = argparse.ArgumentParser(description="Bedrock 통합 WebSocket 채팅 데모")
    parser.add_argument("action", choices=["deploy", "demo", "chat", "destroy"])
    args = parser.parse_args()

    print("-" * 88)
    print("Bedrock AI WebSocket 채팅 데모에 오신 것을 환영합니다!")
    print("-" * 88)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    cf_resource = boto3.resource("cloudformation")
    stack = cf_resource.Stack("python-example-code-apigateway-websocket-chat-bedrock")
    sock_gateway = ApiGatewayWebsocket(stack.name, boto3.client("apigatewayv2"))

    if args.action == "deploy":
        print("Bedrock 통합 리소스 배포 중...")
        deploy(stack.name, cf_resource)
        print("배포 완료! 'demo' 플래그로 API를 생성하세요.")
    elif args.action == "chat":
        print("Bedrock AI 채팅 데모 시작...")
        _, api_endpoint = sock_gateway.get_websocket_api_info()
        asyncio.run(chat_demo(f"{api_endpoint}/test"))
    elif args.action in ["demo", "destroy"]:
        lambda_role_name = None
        lambda_function_name = None
        for resource in stack.resource_summaries.all():
            if resource.resource_type == "AWS::IAM::Role":
                lambda_role_name = resource.physical_resource_id
            elif resource.resource_type == "AWS::Lambda::Function":
                lambda_function_name = resource.physical_resource_id
        
        if args.action == "demo":
            print("Bedrock AI WebSocket API 생성 중...")
            account = boto3.client("sts").get_caller_identity().get("Account")
            usage_demo(
                sock_gateway, account, lambda_role_name,
                boto3.resource("iam"), lambda_function_name,
                boto3.client("lambda")
            )
            print("'chat' 플래그로 AI 채팅을 테스트하세요.")
        elif args.action == "destroy":
            print("리소스 정리 중...")
            destroy(sock_gateway, lambda_role_name, boto3.resource("iam"), stack, cf_resource)
            print("정리 완료!")

    print("-" * 88)


if __name__ == "__main__":
    main()