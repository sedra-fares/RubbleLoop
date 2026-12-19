# UI-001 · Unified RubbleLoop frontend

UI-001 delivers the shared visual system and the Overview/AI Spatial Workspace shell. The design uses a shared Streamlit theme, responsive components, local artwork, two in-session routes, and existing RubbleLoop API contracts.

- Overview presents independent data sections, source metadata, diagnostics, and clearly scoped population estimates.
- AI Spatial Workspace combines assistant responses, exact backend-delivered geometry, manual map exploration, priority and DBSCAN modes, and grouped results.
- Shared components, navigation, response handling, workspace state, and map presentation are separated into focused frontend modules.
- No dependency or backend implementation changes are required by the frontend.

The generated Overview artwork is illustrative. Population is limited to mapped residential zones. Geographic relationships reflect spatial intersection, and the application does not certify operational safety or suitability.

See the [Phase 5 acceptance report](../../documentation/frontend_final_acceptance.md) and [official FE-008–FE-018 task record](../phase_05_frontend/FE-008-through-FE-018.md) for coverage, verification, and remaining acceptance limits.
