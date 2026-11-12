# FinDecode frontend

React + Vite chat interface for FinDecode. See [`docs/FRONTEND.md`](../docs/FRONTEND.md) for structure,
API contract, design notes and limitations.

```bash
cp .env.example .env   # optional: VITE_API_BASE_URL (dev default http://localhost:8000, build default same origin)
npm ci
npm run dev            # development server
npm run lint && npm test && npm run build
```
