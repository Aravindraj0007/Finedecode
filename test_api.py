from fastapi.testclient import TestClient
from backend.main import app
from backend.services.sarvam_language import LANGUAGE_PROMPT

client = TestClient(app)
response = client.post('/api/chat/query', json={'query': 'hi', 'include_audio_response': False})
print('STATUS:', response.status_code)
print('JSON:', response.json())
