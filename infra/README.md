# Infrastructure (not initialized)

This will be the AWS CDK app described in `docs/ARCHITECTURE.md` section 2.3:
ECS Fargate service/task definition, EventBridge Scheduler weekly rule, DynamoDB
table, Secrets Manager secret for `STEDI_API_KEY`, CloudWatch log group and
alarms, and a least-privilege task IAM role.

**Status:** not started, and nothing here should be deployed without explicit
user approval. Scoped for `docs/IMPLEMENTATION_PLAN.md` Phase 6, after the
backend's live Stedi/Bedrock/DynamoDB integrations (Phases 3–4) are proven
locally. CDK language (Python vs. TypeScript) is an open decision — see
`docs/ARCHITECTURE.md` section 6.
