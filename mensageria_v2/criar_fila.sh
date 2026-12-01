#!/usr/bin/env bash
# Cria a fila "guias" no ElasticMQ (visibility timeout de 15 s).
# Uso: ./criar_fila.sh        -> fila simples
#      ./criar_fila.sh dlq    -> fila com DLQ (maxReceiveCount=3), opcional
export AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x AWS_DEFAULT_REGION=us-east-1
EP="--endpoint-url http://localhost:9324"

if [ "$1" = "dlq" ]; then
  aws sqs create-queue --queue-name guias-dlq $EP
  aws sqs create-queue --queue-name guias $EP --attributes '{
    "VisibilityTimeout":"15",
    "RedrivePolicy":"{\"deadLetterTargetArn\":\"arn:aws:sqs:us-east-1:000000000000:guias-dlq\",\"maxReceiveCount\":\"3\"}"
  }'
else
  aws sqs create-queue --queue-name guias --attributes VisibilityTimeout=15 $EP
fi
