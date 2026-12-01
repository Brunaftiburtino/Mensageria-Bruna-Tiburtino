import argparse
import json

import boto3


ENDPOINT_URL = "http://localhost:9324"
REGION = "us-east-1"

sqs = boto3.client(
    "sqs",
    endpoint_url=ENDPOINT_URL,
    region_name=REGION,
    aws_access_key_id="x",
    aws_secret_access_key="x",
)


def criar_fila(nome, attributes):
    response = sqs.create_queue(QueueName=nome, Attributes=attributes)
    return response["QueueUrl"]


def main():
    parser = argparse.ArgumentParser(description="Cria a fila de guias no ElasticMQ.")
    parser.add_argument(
        "--dlq",
        action="store_true",
        help="cria também uma DLQ e envia mensagens após três recebimentos",
    )
    args = parser.parse_args()

    attributes = {"VisibilityTimeout": "15"}
    if args.dlq:
        dlq_url = criar_fila("guias-dlq", {})
        dlq_arn = sqs.get_queue_attributes(
            QueueUrl=dlq_url, AttributeNames=["QueueArn"]
        )["Attributes"]["QueueArn"]
        attributes["RedrivePolicy"] = json.dumps(
            {"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "3"}
        )
        print("DLQ criada:", dlq_url)

    queue_url = criar_fila("guias", attributes)
    print("Fila criada:", queue_url)
    print("Visibility timeout: 15 segundos")


if __name__ == "__main__":
    main()
