# SkillPulse Learner Success OS

[![PostgreSQL Schema Validation](https://github.com/janvipatel1910/learner-success-platform/actions/workflows/schema-validation.yml/badge.svg)](https://github.com/janvipatel1910/learner-success-platform/actions/workflows/schema-validation.yml)


[![Backend CI](https://github.com/janvipatel1910/learner-success-platform/actions/workflows/backend-ci.yml/badge.svg)](https://github.com/janvipatel1910/learner-success-platform/actions/workflows/backend-ci.yml)

A data-driven learner-success platform for AWS and DevOps training cohorts.

> **Current status:** Live demo on free hosting (Firebase, Render and Neon), synthetic data only. Previously deployed on AWS with Terraform (retired December 2026).

> **Project owner and lead developer:** Janvi Patel

> **Potential pilot organisation:** UpSkills, subject to written approval

## Live Demo

**https://skillpulse-d79a7.web.app**

- Sign-in is **invite-only**. An admin creates each account and sends a one-time set-up link, so there is no public sign-up. Please contact Janvi Patel for a reviewer login.
- The API runs on a free plan that sleeps when idle, so **the first sign-in can take up to a minute**. After that it is fast.
- API readiness check: https://skillpulse-api-2u74.onrender.com/ready
- The live environment contains **synthetic demonstration data only**. No real learner data is stored.

## Current Deployment (free hosting, no payment card)

```mermaid
flowchart LR
    U["Browser"] -->|HTTPS| FH["Firebase Hosting<br/>static frontend"]
    U -->|"Email + password sign-in"| FA["Firebase Authentication"]
    U -->|"HTTPS + Bearer ID token"| R["Render free web service<br/>FastAPI in Docker"]
    R -->|"verify RS256 ID token"| FA
    R -->|"TLS (sslmode=require)"| N[("Neon serverless<br/>PostgreSQL")]
    R -.->|"Admin SDK: create invited user<br/>+ one-time set-up link"| FA
```

| Area | How it is built |
|---|---|
| Frontend hosting | Firebase Hosting (Spark plan) serves `frontend/` with HTTPS, HSTS, `nosniff`, `X-Frame-Options` and referrer-policy headers set in `firebase.json`; deployed with the Firebase CLI |
| API hosting | Render free web service builds `backend/Dockerfile` and runs FastAPI as a non-root container; health check on `/ready` |
| Database | Neon free PostgreSQL over TLS; schema applied with Alembic migrations (0001 to 0007) and loaded with the synthetic seed scripts |
| Authentication | Firebase Authentication (email and password). The API verifies Firebase ID tokens itself with PyJWT: RS256 signature against Google's public keys, issuer, audience, expiry and `auth_time` |
| Authorisation | A verified Firebase `sub` maps to `users.auth_subject`; active organisation memberships in PostgreSQL decide the `student`, `tutor` or `admin` role |
| Onboarding | Invite-only: an admin invites a person in the app, the API uses the Firebase Admin SDK to create the user with no password and returns a one-time set-up link for the admin to send |
| Secrets | Database password and Firebase service-account key stored only as Render environment variables; never committed to Git. The Firebase web config in `frontend/auth.js` is public by design |
| CORS | The API only accepts browser requests from the two Firebase Hosting origins |
| CI | GitHub Actions runs Ruff, unit tests and PostgreSQL integration tests (including an Alembic upgrade/downgrade cycle) on every pull request |
| Cost | £0 a month: all three services are on free plans with no payment card attached, so they pause rather than bill if a limit is reached |

### Why the hosting changed

The project first ran on AWS (details below). In December 2026 the AWS Free plan ended and the account was suspended, so the live site went offline. Rather than pay for a learning project, I moved it to free services: the frontend to Firebase Hosting, the API to Render, the database to Neon, and sign-in from Amazon Cognito to Firebase Authentication. The change came with updated tests (token verification, invitations and configuration) and was merged through pull requests with green CI.

### Known limitations (current hosting)

- The Render free service sleeps after 15 minutes without traffic, so the first request takes up to a minute.
- Single API instance with no automatic failover; Neon's free plan keeps only a short restore window, so there are no long-term backups yet.
- No uptime alarms yet (the AWS CloudWatch monitoring was retired with the AWS account).
- The frontend is deployed by hand with the Firebase CLI; deploying it from GitHub Actions is a next step.
- Real learner data will only be used after written approval from a pilot organisation, a privacy notice and a data retention policy are in place.

## Previous AWS Deployment (retired December 2026)

This is how SkillPulse ran on AWS until the account's free plan ended. The Terraform code is kept in `infrastructure/terraform/` as a record, and the AWS deploy workflow can now only be run by hand.

```mermaid
flowchart LR
    U["Browser"] -->|HTTPS| CF["Amazon CloudFront"]
    CF -->|"/* static files (OAC)"| S3["Private S3 bucket<br/>frontend"]
    CF -->|"/api/*"| EC2["EC2 t4g.small<br/>Docker Compose"]
    U -->|"Sign-in (PKCE)"| COG["Amazon Cognito"]
    subgraph EC2box ["EC2 instance (no SSH)"]
        API["FastAPI"] --> PG[("PostgreSQL 16")]
    end
    EC2 --- API
    API -->|"verify JWT"| COG
    API -.->|"read DB password"| SSM["SSM Parameter Store<br/>SecureString"]
    PG -.->|"nightly pg_dump"| BK["Private S3 bucket<br/>backups (35 days)"]
    GH["GitHub Actions"] -->|"OIDC role"| S3
    GH -->|"SSM Run Command"| EC2
```

| Area | How it is built |
|---|---|
| Infrastructure as Code | All AWS resources defined in Terraform (`infrastructure/terraform/`), remote state in S3 with native locking |
| Frontend hosting | Private S3 bucket served only through CloudFront Origin Access Control, HTTPS enforced, managed security headers |
| API hosting | FastAPI and PostgreSQL in Docker Compose on EC2 (Graviton), fixed Elastic IP, IMDSv2 required, encrypted gp3 volume |
| Network security | API security group accepts port 8000 only from the CloudFront origin-facing prefix list; PostgreSQL has no published port; no SSH port open |
| Administration | AWS Systems Manager Session Manager and Run Command instead of SSH keys |
| Secrets | Database password generated by Terraform and stored as an SSM SecureString; never committed to Git |
| Authentication | Amazon Cognito hosted sign-in with PKCE; the API verifies RS256 access tokens and maps them to database roles |
| Onboarding | Invite-only: an admin invites a person from the app, the API calls Cognito `AdminCreateUser` (temporary password by email) and the user becomes active on first sign-in |
| CI | GitHub Actions runs Ruff, unit tests and PostgreSQL integration tests (including an Alembic upgrade/downgrade cycle) on every pull request |
| CD | On merge to `main`, GitHub Actions assumes a least-privilege IAM role through OIDC (no stored AWS keys), syncs the frontend, invalidates CloudFront, redeploys the API through SSM and runs smoke tests |
| Backups | Nightly `pg_dump` to a private, encrypted, versioned S3 bucket with 35-day expiry; `deploy/restore.sh` verifies a backup in a scratch database |
| Monitoring | CloudWatch alarms emailed through SNS: EC2 status check, CPU high, and an uptime check where a scheduled Lambda calls `/api/ready` (API and PostgreSQL) every 5 minutes; tested with a deliberate outage. See the [runbook](docs/RUNBOOK.md) |
| Cost control | AWS Budgets alerts; free-tier eligible instance type |

### Known limitations of the AWS version

- Traffic between CloudFront and EC2 is HTTP inside AWS; the next step is a private subnet with CloudFront VPC origins.
- Single instance: no automatic failover. A managed database (Amazon RDS) is planned before any real learner use.
- The Cognito user pool was created in the console, not Terraform. Self-registration is disabled by hand so only admins can add people; importing the pool into Terraform is a next step.

## About the Project

SkillPulse is not a generic course-uploading LMS. It is designed to identify where learners are struggling, help tutors resolve blockers and measure whether support improves learner outcomes.

The platform will combine:

- Full-stack product development
- Data analysis and business intelligence
- AWS cloud architecture
- DevOps automation
- Verified-source AI assistance

## Problem Being Solved

Traditional learning platforms normally track content completion and quiz scores. They do not clearly explain:

- Which learners did not understand a class
- Why a learner is falling behind
- Which topics are weak across a cohort
- Which support requests remain unresolved
- Whether tutor intervention improved performance
- Whether a learner is genuinely exam-ready

SkillPulse will turn learner activity into explainable support actions.

## Unique Learner-Intervention Loop

1. Student attends a class
2. Student submits a Green, Yellow or Red understanding check
3. Quiz, lab and attendance evidence is collected
4. The system detects confidence-versus-competence gaps
5. A blocker or tutor intervention is created
6. The tutor responds and records the resolution
7. The learner repeats the relevant activity
8. The platform measures improvement and updates readiness

## Primary Users

### Students

Access learning materials, complete quizzes, submit AWS labs, report blockers and receive an evidence-based revision plan.

### Tutors

Identify learners needing support, respond to blockers, review weak topics and verify whether interventions worked.

### Administrators

Monitor cohort engagement, attendance, readiness, unresolved blockers, certificate eligibility and course outcomes.

## Planned MVP Features

- Student, tutor and administrator authentication
- Cohort and course management
- Recordings, PDFs, notes and assignments
- Hands-on AWS lab submissions
- Topic-based quizzes
- Original 65-question timed mock exams
- Green, Yellow and Red class-understanding checks
- Blocker and tutor-resolution workflow
- Explainable exam-readiness score
- Confidence-versus-competence analysis
- Certificate eligibility tracker
- Admin analytics
- Excel import and export
- Power BI dashboards
- Verified-source AI tutor with citations

## Technology Stack

| Area | Technologies |
|---|---|
| Frontend | HTML, CSS and JavaScript (React rebuild planned) |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| Data Analysis | PostgreSQL analytics views (Python and Pandas pipeline planned) |
| Business Intelligence | Power BI, Excel (planned) |
| Hosting (current) | Firebase Hosting, Firebase Authentication, Render (Docker), Neon PostgreSQL |
| Cloud (previous) | AWS: S3, CloudFront, EC2, Cognito, Systems Manager, IAM, Budgets, CloudWatch, Lambda, SNS |
| DevOps | Git, GitHub Actions, Docker, Terraform |
| Testing | Pytest, Ruff |
| AI | Retrieval from approved course sources with citations (planned) |

## Planned Data Flow

```mermaid
flowchart TD
    A["Student and Tutor App"] --> B["JavaScript Frontend"]
    B --> C["Python FastAPI"]
    C --> D["PostgreSQL"]
    D --> E["Python and SQL Analytics"]
    E --> F["Power BI Dashboards"]
    C --> G["Firebase Authentication"]
```

## Current Implementation

| Feature | Status |
|---|---|
| SC-001 PostgreSQL product data model | Complete |
| PostgreSQL 16 execution validation | Complete |
| 29 relational tables | Complete |
| 7 analytics views | Complete |
| SC-002 reusable validation script | Implemented |
| Docker Compose development database | Implemented |
| GitHub Actions schema validation | Implemented |
| SC-003 FastAPI backend foundation | Implemented |
| PostgreSQL readiness integration | Implemented |
| Containerized non-root API service | Implemented |
| Backend quality and test CI | Implemented |
| SC-004 Alembic database migrations | Implemented |
| Reversible upgrade and downgrade cycle | Validated |
| Deterministic synthetic learner data | Implemented |
| Synthetic analytics-view coverage | Validated |
| SC-005 Bearer-token verification (Cognito, now Firebase ID tokens) | Implemented |
| Database-backed organisation role authorization | Implemented |
| Protected current-user API endpoint | Implemented |
| Authentication and RBAC security tests | Validated |
| SC-006 organisation-scoped catalog API | Implemented |
| Course, topic and cohort management | Implemented |
| Admin-write and member-read authorization | Validated |
| Catalog API and PostgreSQL integration tests | Validated |
| SC-007 organisation-scoped cohort enrollment API | Implemented |
| Personal cohort membership and roster operations | Implemented |
| Assigned-tutor and administrator authorization | Validated |
| Enrollment API and PostgreSQL integration tests | Validated |
| SC-008 organisation-scoped class-session API | Implemented |
| Cohort session read, create and update operations | Implemented |
| Learner, assigned-tutor and administrator authorization | Validated |
| Class-session API and PostgreSQL integration tests | Validated |
| SC-009 organisation-scoped session engagement API | Implemented |
| Attendance and understanding-check operations | Implemented |
| Learner self-service and staff authorization | Validated |
| Session-engagement API and PostgreSQL integration tests | Validated |
| SC-010 organisation-scoped blocker and intervention API | Implemented |
| Learner blocker reporting and personal history | Implemented |
| Assigned-tutor and administrator authorization | Validated |
| Blocker lifecycle, intervention and PostgreSQL tests | Validated |
| Learner, tutor and certificate web pages (HTML/JavaScript) | Implemented |
| Certificate eligibility and issuance API | Implemented |
| Free hosting on Firebase, Render and Neon | Live |
| Tutor cohort insights: confidence vs quiz results, hidden strugglers, topics to re-teach | Implemented |
| Firebase Authentication with invite-only set-up links | Implemented |
| AWS deployment with Terraform (S3, CloudFront, EC2, Cognito) | Retired (Dec 2026) |
| GitHub Actions continuous deployment to AWS through OIDC | Retired (Dec 2026) |
| Nightly PostgreSQL backups to S3 with restore check | Retired (Dec 2026) |
| React learner portal | Planned |
| Python analytics pipeline | Planned |
| Power BI dashboard | Planned |

## Local Development

### Requirements

- Git
- Docker Desktop
- Docker Compose

### Validate the Complete Database Schema

Run:

```bash
./scripts/validate_schema.sh
```

Expected result:

```text
Schema transaction completed successfully.
Validated tables: 29
Validated views: 7
SkillPulse schema validation PASSED.
```

The script creates an isolated PostgreSQL 16 container, validates the complete schema, checks the expected database-object counts and automatically removes the test container.

### Start the Development Database

```bash
docker compose up -d database
docker compose run --rm migration
```

Check database health:

```bash
docker compose ps
```

Stop the development database:

```bash
docker compose down
```

The local PostgreSQL service uses port `55432` by default.
### Start the Complete Application Stack

Build and start PostgreSQL and the FastAPI service:

```bash
docker compose up -d --build
```

Check container health:

```bash
docker compose ps
```

Verify API and database readiness:

```bash
curl -fsS http://127.0.0.1:8000/ready
```

Available local endpoints:

- API information: `http://127.0.0.1:8000/`
- Liveness: `http://127.0.0.1:8000/health`
- Readiness: `http://127.0.0.1:8000/ready`
- OpenAPI documentation: `http://127.0.0.1:8000/docs`

Stop the application stack without deleting the database volume:

```
docker compose down
```


### Configure Firebase Authentication

SkillPulse validates Firebase Authentication ID tokens. Configure the trusted Firebase project in `.env`:

```dotenv
FIREBASE_PROJECT_ID=replace_with_firebase_project_id
# Only needed to create invitations. Paste the service-account JSON as one line.
# Never commit a real value.
FIREBASE_SERVICE_ACCOUNT_JSON=
JWT_CLOCK_SKEW_SECONDS=30
```

The API verifies:

- RS256 signatures using Google's published Firebase signing keys
- Issuer `https://securetoken.google.com/<project-id>` and audience `<project-id>`
- Required `sub`, `auth_time`, issue-time and expiry claims
- Token expiration with controlled clock skew

A verified Firebase `sub` is mapped to `users.auth_subject`. Active organisation memberships in PostgreSQL remain the authorization source for `student`, `tutor` and `admin` roles; nothing in the token is trusted as an application role.

Request the authenticated SkillPulse identity:

```bash
export FIREBASE_ID_TOKEN="replace_with_id_token"

curl -fsS \
  -H "Authorization: Bearer ${FIREBASE_ID_TOKEN}" \
  http://127.0.0.1:8000/api/v1/auth/me
```

Missing or invalid credentials return `401`, authenticated subjects without an active SkillPulse identity return `403`, and unavailable authentication or identity infrastructure returns `503`.

### Use the Course Catalog API

All catalog requests require a verified bearer token and the authorized organisation context in the `X-Organization-ID` header.

| Resource | Endpoint | Supported methods |
|---|---|---|
| Courses | `/api/v1/catalog/courses` | `GET`, `POST` |
| Course | `/api/v1/catalog/courses/{course_id}` | `GET`, `PUT` |
| Topics | `/api/v1/catalog/courses/{course_id}/topics` | `GET`, `POST` |
| Topic | `/api/v1/catalog/courses/{course_id}/topics/{topic_id}` | `GET`, `PUT` |
| Cohorts | `/api/v1/catalog/courses/{course_id}/cohorts` | `GET`, `POST` |
| Cohort | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}` | `GET`, `PUT` |

Active `student`, `tutor` and `admin` organisation members can read catalog records. Only administrators can create or update them. Cross-organisation access is denied, and lifecycle status changes are used instead of destructive delete endpoints.
### Use the Cohort Enrollment API

Enrollment requests require a verified bearer token and the authorised organisation context in the `X-Organization-ID` header.

| Resource | Endpoint | Supported methods |
|---|---|---|
| My memberships | `/api/v1/catalog/my-cohort-memberships` | `GET` |
| Cohort roster | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/members` | `GET`, `POST` |
| Roster member | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/members/{membership_id}` | `GET`, `PUT` |

Students, tutors and administrators can list their own memberships. Administrators can read and manage rosters. Tutors can read a roster only when they hold an active tutor assignment in that cohort. Students cannot read rosters, and only administrators can create or update memberships.




### Use the Class Session API

Class-session requests require a verified bearer token and the authorised organisation context in the `X-Organization-ID` header.

| Resource | Endpoint | Supported methods |
|---|---|---|
| Cohort sessions | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/sessions` | `GET`, `POST` |
| Class session | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/sessions/{session_id}` | `GET`, `PUT` |


Active learners can read sessions only in cohorts where they hold an active learner membership. Assigned active tutors can read, create and update sessions in their cohorts. Administrators can read and manage sessions across their organisation. Topics must belong to the cohort's course, timestamps must include a timezone, and cancellation uses the `cancelled` lifecycle status instead of deletion.
### Use the Session Engagement API

Session-engagement requests require a verified bearer token and the authorised organisation context in the `X-Organization-ID` header.

| Resource | Endpoint | Supported methods |
|---|---|---|
| Attendance roster | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/sessions/{session_id}/attendance` | `GET` |
| My attendance | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/sessions/{session_id}/my-attendance` | `GET` |
| Learner attendance | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/sessions/{session_id}/attendance/{learner_id}` | `PUT` |
| Understanding roster | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/sessions/{session_id}/understanding-checks` | `GET` |
| My understanding check | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/sessions/{session_id}/my-understanding-check` | `GET`, `PUT` |

Active learners can retrieve only their own attendance and understanding check, and can submit only their own Green, Yellow or Red response. Assigned tutors and administrators can view engagement rosters and record attendance. Engagement writes require a completed session, attendance minutes cannot exceed the session duration, and confidence scores are generated by PostgreSQL.

### Use the Blocker and Intervention API

Blocker and intervention requests require a verified bearer token and the authorised organisation context in the `X-Organization-ID` header.

| Resource                | Endpoint                                                                                                        | Supported methods |
| ----------------------- | --------------------------------------------------------------------------------------------------------------- | ----------------- |
| My blockers             | `/api/v1/catalog/my-blockers`                                                                                   | `GET`             |
| My blocker              | `/api/v1/catalog/my-blockers/{blocker_id}`                                                                      | `GET`             |
| Create my blocker       | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/my-blockers`                                           | `POST`            |
| Cohort blockers         | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/blockers`                                              | `GET`             |
| Cohort blocker          | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/blockers/{blocker_id}`                                 | `GET`, `PUT`      |
| Blocker interventions   | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/blockers/{blocker_id}/interventions`                   | `POST`            |
| Intervention completion | `/api/v1/catalog/courses/{course_id}/cohorts/{cohort_id}/blockers/{blocker_id}/interventions/{intervention_id}` | `PUT`             |

Active learners can create and review only their own blockers. Assigned active tutors can review and manage blockers in their cohorts, create interventions and complete their own interventions. Administrators can review and manage organisation-scoped blockers. Blocker mutations append audit events atomically, resolved and closed blockers require a resolution summary, and destructive deletion is not exposed.


### Manage Database Migrations

The migration service waits for PostgreSQL to become healthy before applying the latest revision.

Apply all pending migrations:

```bash
docker compose run --rm migration
```

Inspect the current revision:

```bash
docker compose run --rm migration python -m alembic current
```

Downgrade one revision when validating rollback behavior:

```bash
docker compose run --rm migration python -m alembic downgrade -1
```

### Load Synthetic Demonstration Data

After installing the Python project, load the deterministic fictional dataset:

```bash
python scripts/seed_synthetic_data.py
```

The seed is idempotent, uses reserved `.example` email addresses, populates all seven analytics views and is blocked when `ENVIRONMENT=production`.

### Run the FastAPI Source Locally

Create and activate a virtual environment, then install the project:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install ".[dev]"
```

Start the source application:

```bash
PYTHONPATH=backend python -m uvicorn skillpulse.main:app \
  --host 127.0.0.1 \
  --port 8000
```

### Run Backend Validation

```bash
ruff check backend scripts tests
pytest -m "not integration"
RUN_DATABASE_TESTS=true RUN_SEED_TESTS=true pytest -m integration
```

## Repository Structure

```text
learner-success-platform/
|-- .github/
|   `-- workflows/
|       |-- backend-ci.yml
|       `-- schema-validation.yml
|-- analytics/
|   |-- excel/
|   |-- powerbi/
|   |-- python/
|   `-- sql/
|-- backend/
|   |-- database/
|   |   `-- schema.sql
|   |-- migrations/
|   |   |-- sql/
|   |   |-- versions/
|   |   `-- env.py
|   |-- skillpulse/
|   |   |-- api/
|   |   |-- core/
|   |   |-- db/
|   |   |-- schemas/
|   |   `-- main.py
|   `-- Dockerfile
|-- data/
|   `-- sample/
|       `-- skillpulse_seed.sql
|-- docs/
|   |-- PRODUCT_CHARTER.md
|   |-- DATA_MODEL.md
|   |-- SC-001_VALIDATION.md
|   |-- SC-002_SCHEMA_CI.md
|   |-- SC-003_FASTAPI_FOUNDATION.md
|   |-- SC-004_DATABASE_MIGRATIONS_AND_SEED_DATA.md
|   |-- SC-005_AUTHENTICATION_AUTHORIZATION.md
|   |-- SC-006_COURSE_TOPIC_COHORT_API.md
|   |-- SC-007_COHORT_ENROLLMENT_API.md
|   |-- SC-008_CLASS_SESSION_API.md
|   |-- SC-009_SESSION_ENGAGEMENT_API.md
|   `-- SC-010_BLOCKER_INTERVENTION_API.md

|-- frontend/
|-- infrastructure/
|   `-- terraform/
|-- scripts/
|   |-- __init__.py
|   |-- seed_synthetic_data.py
|   `-- validate_schema.sh
|-- tests/
|   `-- backend/
|       |-- conftest.py
|       |-- test_auth.py
|       |-- test_authorization.py
|       |-- test_catalog_cohorts.py
|       |-- test_catalog_courses.py
|       |-- test_catalog_database.py
|       |-- test_catalog_schemas.py
|       |-- test_catalog_topics.py
|       |-- test_cohort_enrollment_database.py
|       |-- test_cohort_enrollments.py
|       |-- test_enrollment_schemas.py
|       |-- test_config.py
|       |-- test_database.py
|       |-- test_health.py
|       |-- test_identity.py
|       |-- test_migrations_and_seed.py
|       `-- test_seed_data.py
|-- .dockerignore
|-- .env.example
|-- .gitignore
|-- alembic.ini
|-- compose.yaml
|-- pyproject.toml
`-- README.md
```


## Database Foundation

The validated PostgreSQL design currently includes:

- Multi-organisation membership
- Student, tutor and administrator roles
- Courses, topics, cohorts and sessions
- Attendance and understanding checks
- Quizzes and 65-question mock exams
- Hands-on lab evidence
- Learner blockers and tutor interventions
- Versioned readiness models
- Explainable readiness snapshots
- Certificate eligibility
- Verified AI sources and citations
- Append-only audit history
- Analytics-ready reporting views

## Documentation

- [Operations runbook](docs/RUNBOOK.md)
- [Product charter](docs/PRODUCT_CHARTER.md)
- [Product data model](docs/DATA_MODEL.md)
- [SC-001 PostgreSQL validation](docs/SC-001_VALIDATION.md)
- [SC-002 schema CI implementation](docs/SC-002_SCHEMA_CI.md)

- [SC-003 FastAPI backend foundation](docs/SC-003_FASTAPI_FOUNDATION.md)

- [SC-004 database migrations and synthetic data](docs/SC-004_DATABASE_MIGRATIONS_AND_SEED_DATA.md)

- [SC-005 authentication and organisation authorization](docs/SC-005_AUTHENTICATION_AUTHORIZATION.md)
- [SC-006 course, topic and cohort management API](docs/SC-006_COURSE_TOPIC_COHORT_API.md)
- [SC-007 cohort enrollment and roster API](docs/SC-007_COHORT_ENROLLMENT_API.md)
- [SC-008 class-session management API](docs/SC-008_CLASS_SESSION_API.md)
- [SC-009 session attendance and understanding-check API](docs/SC-009_SESSION_ENGAGEMENT_API.md)

* [SC-010 learner blocker and tutor intervention API](docs/SC-010_BLOCKER_INTERVENTION_API.md)



## Relationship to Beginner Cloud Journey

The existing `beginner-cloud-journey` repository remains an independent AWS-learning project. SkillPulse may later reuse approved educational concepts or public learning resources, but learner records, application logic and analytics remain inside this separate product repository.

## Responsible Data Principles

- Use synthetic learner data during public development
- Never commit student personal information
- Never store AWS secret keys in lab evidence
- Restrict students to their own records
- Restrict tutors to assigned cohorts
- Keep readiness decisions explainable
- Version all readiness-scoring rules
- Record sensitive administrative actions
- Define retention and deletion procedures before a real pilot
- Obtain written permission before using UpSkills branding or course content

## Project Goal

SkillPulse will demonstrate how full-stack development, data analytics, AWS and DevOps can work together to improve real learner outcomes. Success will be measured through learner progress, blocker resolution, tutor efficiency and explainable exam readiness—not only content completion.
