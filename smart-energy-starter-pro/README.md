
# Smart Energy Orchestrator — PRO (React + FastAPI)
Adds **Gamification**, **Tokenized Green Credits (demo)**, and **AI-like Forecasting** to Mode-1 (Decision Support).

Run backend:
  cd backend
  python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
  pip install -r requirements.txt
  uvicorn main:app --reload

Run frontend:
  cd frontend
  npm install
  npm run dev

New endpoints:
  /api/forecasts, /api/leaderboard, /api/tokens/ledger, /api/tokens/trade
