# Sentellent

Phase 1 production-grade multi-tenant AI chief of staff.

## What is implemented

- FastAPI backend with versioned `/api/v1` routes
- Google OAuth sign-in, JWT sessions, Redis-backed session cache
- LangGraph agent orchestration with Groq LLM integration and memory extraction
- **Phase 2:** Gmail inbox tools, Google Calendar list/create tools, email-driven memory updates
- PostgreSQL + pgvector-ready memory persistence (Alembic migrations)
- React + TypeScript + Tailwind chat UI
- Docker Compose for local development
- Terraform AWS foundation (ECS Fargate, API Gateway, RDS, Redis, Amplify)
- GitHub Actions CI/CD with Alembic migrations in deploy pipeline

## Local development

### Prerequisites

- Python 3.12+
- Node.js 22+
- Docker (optional, for Postgres/Redis)
- Google Cloud OAuth credentials (required for sign-in)

### Google OAuth (local)

1. Create an OAuth 2.0 **Web application** client in [Google Cloud Console](https://console.cloud.google.com/apis/credentials).
2. Add **Authorized JavaScript origins**: `http://localhost:5173`
3. Add **Authorized redirect URI**: `http://localhost:8000/api/v1/auth/google/callback`
4. Add test users (including `harisankar@sentellent.com` for Sentellent review).
5. Copy the client ID and secret into `backend/.env`:

```bash
GOOGLE_OAUTH_CLIENT_ID=your-client-id
GOOGLE_OAUTH_CLIENT_SECRET=your-client-secret
GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8000/api/v1/auth/google/callback
FRONTEND_URL=http://localhost:5173
```

### Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# Edit .env with Google OAuth credentials and GROQ_API_KEY
alembic upgrade head
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open `http://localhost:5173`, click **Connect Google Workspace**, then chat. Try:

- `I hate 9 AM meetings.`
- `Project X is delayed.`

Memory appears in the sidebar and influences later responses.

Try workspace-aware prompts after connecting Google:

- `What's important in my inbox?`
- `Schedule a 30-min call with Rahul next week, avoid mornings.`
- `Show my calendar for the next 7 days.`

### Full stack with Docker Compose

Set Google OAuth credentials in `backend/.env`, then:

```bash
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000/api/v1/health`

## Environment variables

See [docs/environment-variables.md](docs/environment-variables.md) and service `.env.example` files.

Required for live LLM responses:

- `GROQ_API_KEY`

Required for sign-in:

- `GOOGLE_OAUTH_CLIENT_ID`
- `GOOGLE_OAUTH_CLIENT_SECRET`

## Deployment

1. Configure Terraform variables in [infra/terraform/terraform.tfvars.example](infra/terraform/terraform.tfvars.example)
2. Apply infrastructure: `terraform init && terraform apply`
3. Connect the Amplify app to your GitHub repository (or use the repository URL in Terraform)
4. Configure GitHub secrets for [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml):
   - `AWS_DEPLOY_ROLE_ARN`, `DATABASE_URL`
   - `AMPLIFY_APP_ID`, `AMPLIFY_BRANCH_NAME` (from Terraform output `amplify_app_id`)
5. Push to `main` to run tests, migrations, backend deploy, and Amplify frontend release

## Project layout

- `frontend/` - React/Vite UI (deployed via AWS Amplify)
- `backend/` - FastAPI + LangGraph agent
- `infra/terraform/` - AWS infrastructure
- `docs/` - shared documentation
- `agent-output/` - planning and implementation artifacts
