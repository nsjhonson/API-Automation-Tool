# API Automation Tool (Python + Requests + Flask)

A Python-based automated API testing framework with:
- GET/POST automation
- Retry logic & backoff
- JSON validation & schema support
- Logging & response saving
- Local Flask mock server for testing

## Run locally

1. Install dependencies:

  
2. Start mock server:


3. Run automation:


## Project structure
- pi_automation.py — main test runner
- mock_server.py — local Flask server
- config.json — endpoints & settings
- esponses/ — saved responses (ignored from git)
- .gitignore — ignores venv, responses, logs
