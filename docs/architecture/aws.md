# AWS architecture

The diagrams below reflect the resources and runtime boundaries currently created by the two
isolated AWS CDK stacks. Roadmap components that are not yet deployed are deliberately omitted.

## Demo Architecture

The demo template restricts the resources it creates. Check your account terms and potential costs before deploying. It uses synthetic data, a
deterministic model adapter, and process memory; a Lambda cold start or redeployment can erase all
state.

```mermaid
flowchart LR
    Analyst["Demo analyst"] -->|"HTTPS + development identity headers"| HttpApi["Amazon API Gateway<br/>HTTP API"]
    HttpApi -->|"Lambda proxy integration"| Api["AWS Lambda container<br/>FastAPI API"]

    subgraph Runtime["Single ephemeral Lambda runtime"]
        Api --> Graph["LangGraph supervisor"]
        Graph --> Security["Security reviewer"]
        Graph --> Legal["Legal reviewer"]
        Graph --> Finance["Financial reviewer"]
        Security --> Synthesis["Typed synthesis + recommendation"]
        Legal --> Synthesis
        Finance --> Synthesis
        Model["Deterministic model adapter<br/>no external model calls"]
        Memory["In-memory cases, checkpoints<br/>retrieval, approvals"]
        Graph <--> Model
        Api <--> Memory
        Graph <--> Memory
        Synthesis -->|"typed response"| Api
    end

    Api -.->|"application logs"| Logs["Amazon CloudWatch Logs<br/>7-day retention"]
    Budget["AWS Budgets<br/>USD 1 alert"] -.-> Account["AWS account billing"]

    Guard["CDK synthesis guard"] -.->|"rejects Bedrock, AgentCore, VPC,<br/>RDS, ECS, OpenSearch and Step Functions"| Runtime
```

## Production Architecture

Production is intentionally billable and durable. Public traffic terminates at a protected load
balancer; application workloads run in private subnets, and PostgreSQL runs in isolated Multi-AZ
database subnets. Human approval is outside the cognitive agent loop.

```mermaid
flowchart TB
    Analyst["Enterprise analyst"] -->|"sign in"| IdP["Enterprise OIDC provider"]
    IdP -->|"short-lived access token"| Analyst
    Analyst -->|"HTTPS + bearer token"| DNS["Amazon Route 53"]
    AgentClient["Authorized agent client"]

    subgraph AwsAccount["Production AWS account"]
        DNS --> WAF["AWS WAF<br/>managed rule groups"]

        subgraph VPC["VPC across three Availability Zones"]
            subgraph Public["Public subnets"]
                ALB["Application Load Balancer<br/>TLS certificate"]
                NAT["Three NAT gateways"]
            end

            subgraph Application["Private application subnets"]
                API["ECS Fargate API<br/>FastAPI, 2-10 tasks"]
                Outbox["ECS Fargate outbox workers<br/>two tasks"]
                MCP["ECS Fargate MCP server<br/>two tasks + Cloud Map"]
                ApprovalLambda["Approval-status Lambda"]
                AgentRuntime["Bedrock AgentCore Runtime<br/>LangGraph multi-agent workflow"]
            end

            subgraph Database["Private isolated database subnets"]
                Postgres["Amazon RDS PostgreSQL 16<br/>Multi-AZ + pgvector"]
            end

            S3Endpoint["S3 gateway endpoint"]

            ALB -->|"OIDC-protected API requests"| API
            API -->|"cases, reviews, checkpoints,<br/>actions and transactional outbox"| Postgres
            Outbox <-->|"leased outbox records"| Postgres
            MCP <-->|"approved immutable actions"| Postgres
            ApprovalLambda -->|"read committed action status"| Postgres
            AgentRuntime <-->|"durable LangGraph checkpoints"| Postgres
            API -->|"private service discovery"| MCP
            API --> S3Endpoint
        end

        WAF --> ALB

        AgentClient -->|"invoke stable endpoint"| AgentEndpoint["AgentCore Runtime endpoint"]
        AgentEndpoint --> AgentRuntime

        API -->|"Bedrock Converse"| Bedrock["Amazon Bedrock<br/>approved foundation model"]
        AgentRuntime -->|"model invocation"| Bedrock
        S3Endpoint --> Evidence["Amazon S3 evidence bucket<br/>KMS, versioning, Object Lock"]

        Outbox -->|"idempotent start execution"| StepFunctions["AWS Step Functions Standard<br/>formal human-approval workflow"]
        StepFunctions -->|"poll every five minutes"| ApprovalLambda

        API -.-> Telemetry["CloudWatch Logs, metrics and alarms"]
        Outbox -.-> Telemetry
        MCP -.-> Telemetry
        StepFunctions -.-> Telemetry
        AgentRuntime -.-> Observability["AgentCore telemetry<br/>CloudWatch + AWS X-Ray"]

        KMS["AWS KMS customer-managed key"] -.->|"encrypts"| Postgres
        KMS -.->|"encrypts"| Evidence
        KMS -.->|"encrypts"| Telemetry
        BudgetProd["AWS Budgets<br/>monthly production alert"] -.-> Billing["Production AWS account spend"]
    end

    API -.->|"validate issuer, audience and JWKS"| IdP
    MCP -->|"narrow idempotent write<br/>only after approval"| SupplierSystem["Simulated supplier system"]
```

See the [AWS deployment runbook](../runbooks/aws-deployment.md).
