# Discharge Summary Agent

Agentic AI that reads a patient's source notes and drafts a structured discharge
summary for clinician review — never fabricating clinical facts.

## Setup
```
python -m venv .venv && .venv\Scripts\activate   # Windows
pip install -r requirements.txt
copy .env.example .env   # add ANTHROPIC_API_KEY (optional; runs offline with mock)
```

## Run
```
python -m app.run --patient patient_2
python -m app.run --all
```

Outputs: `outputs/drafts/`, `outputs/traces/`, `outputs/escalations/`.
(Full README written in the final task.)
