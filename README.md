# NyayamGPT

Multilingual Indian AI legal assistant built with Agentic RAG. Ask legal questions and get answers grounded in retrieved legal text, with citations and response validation.

## How it works
- Query classification and mode routing (agents in `backend/app/agents/`)
- Vector retrieval over Indian legal corpora (BNS, BNSS, BSA, CPC, HMA and more in `backend/data/`)
- Gemini 2.5 Flash for generation, with citation resolution and a validator agent that checks responses before returning them
- Auth, document upload, chat history, rate limiting, caching and tracing in the FastAPI backend

## Tech
- Backend: Python · FastAPI · Uvicorn · SQLAlchemy · Chroma vector store · Redis cache
- Frontend: React · TypeScript · Vite · Tailwind CSS
- AI: Agentic RAG · Gemini 2.5 Flash · NLP · vector retrieval

## Run it
Backend:
```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
cp .env.example .env         # add your GEMINI_API_KEY
python -m uvicorn app.main:app --reload --port 8000
```
Frontend:
```bash
cd frontend
npm install
npm run dev                  # http://localhost:3000
```
On Windows you can also use `start-nyayamgpt.bat` after setup.

Note: the generated vector store is not committed; it is rebuilt from the data files on first run.

## Author
Mohammed Ashfaq — B.Tech CSE (AI & ML), Doha, Qatar
GitHub: https://github.com/mohdashfaq3027-ai · LinkedIn: https://www.linkedin.com/in/mohammed-ashfaq-b499193b4
