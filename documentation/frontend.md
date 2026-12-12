# RubbleLoop Frontend

## Overview

The RubbleLoop frontend uses Streamlit as the presentation
layer of the spatial decision support system.

The frontend communicates with FastAPI and does not implement
independent spatial analysis algorithms or directly access
restricted spatial datasets.

## Running the Application

Activate the project virtual environment.

Start the backend:

```sh
python -m uvicorn rubbleloop.backend.main:app --reload
```

In a separate terminal, start the frontend:

```sh
python -m streamlit run frontend/app.py
```

Default frontend URL: http://localhost:8501

Default backend URL: http://127.0.0.1:8000

## Frontend Structure

- `frontend/app.py`: Main Streamlit application and navigation.
- `frontend/api_client.py`: Shared HTTP client and error handling.
- `frontend/__init__.py`: Frontend package initialization.

## Backend Configuration

The API client uses the RUBBLELOOP_API_URL environment
variable when provided.

Otherwise, it connects to http://127.0.0.1:8000.

## Implemented Features

- Application layout and sidebar navigation.
- Backend health monitoring.
- API version display.
- Approved vector layer availability.
- Dataset availability indicators.
- Connection and API error handling.
- Reusable JSON API client.

## Application Modules

- Overview
- Interactive Map
- Spatial Statistics
- Debris Hotspots
- Priority Analysis
- AI Assistant

The Overview module is implemented in FE-001.

The remaining modules have navigation placeholders
and will be implemented in subsequent tasks.

## Testing

Run the frontend API client tests:

```sh
python -m pytest tests/test_frontend_api.py -v
```

The tests use mocked HTTP responses and do not require
a running backend or restricted spatial datasets.

## Limitations

Dataset availability refers to the configured vector layers.

Availability does not independently confirm dataset quality,
completeness, or current field conditions.

The frontend supports exploratory analysis and reconstruction
planning and does not certify operational safety.
