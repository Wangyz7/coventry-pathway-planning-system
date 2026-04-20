# PPT Diagrams

## 1. Code Structure Diagram

```mermaid
flowchart TB
    subgraph FE["Frontend Pages"]
        I["index.html<br/>Home"]
        P["planner.html + planner.js<br/>Input Module"]
        R["results.html + app.js<br/>Output Module"]
        C["comparison.html + comparison.js<br/>Scenario Comparison"]
        E["careers.html + careers.js<br/>Career Outlook"]
    end

    subgraph FE_SHARED["Shared Frontend Modules"]
        API["api.js<br/>POST / GET wrapper"]
        STORE["storage.js<br/>profile persistence"]
        UI["ui.js<br/>bilingual / safe rendering"]
        GRAPH["graph.js<br/>graph build + render + filters"]
    end

    subgraph BE["Backend Entry"]
        SERVER["server.py<br/>ThreadingHTTPServer + API router"]
    end

    subgraph SERVICE["Core Services"]
        ENGINE["reasoning_engine.py<br/>route evaluation"]
        RETRIEVAL["retrieval_service.py<br/>evidence retrieval"]
        COMPARE["comparison_service.py<br/>scenario diff"]
        CAREER["career_service.py<br/>subject-based career profile"]
        CITATION["citation_builder.py<br/>citation tags"]
        GUARD["guardrails.py<br/>evidence / citation / rule checks"]
        PROMPT["prompt_builder.py<br/>LLM prompts"]
        LLM["llm_service.py<br/>OpenAI optional enhancement"]
        SCHEMA["response_schema.py<br/>response shaping"]
    end

    subgraph DATA["Data Layer"]
        MODEL["models.py / DataStore"]
        LOADER["data_loader.py / DataLoader"]
        D1["programmes.json"]
        D2["entry_routes.json"]
        D3["qualifications.json"]
        D4["requirements.json"]
        D5["evidence.json"]
        D6["evidence_chunks.json"]
        D7["career_paths.json"]
        D8["career_route_profiles.json"]
    end

    I --> P
    P --> STORE
    R --> API
    R --> STORE
    R --> UI
    R --> GRAPH
    C --> API
    C --> STORE
    C --> UI
    E --> API
    E --> STORE
    E --> UI
    API --> SERVER

    SERVER --> ENGINE
    SERVER --> RETRIEVAL
    SERVER --> COMPARE
    SERVER --> CAREER
    SERVER --> CITATION
    SERVER --> GUARD
    SERVER --> PROMPT
    SERVER --> LLM
    SERVER --> SCHEMA

    ENGINE --> MODEL
    RETRIEVAL --> MODEL
    CAREER --> D7
    CAREER --> D8
    MODEL --> LOADER
    LOADER --> D1
    LOADER --> D2
    LOADER --> D3
    LOADER --> D4
    LOADER --> D5
    LOADER --> D6
```

## 2. Main Program Flow Diagram

```mermaid
flowchart TD
    A["User enters profile<br/>qualification / grades / English / campus / mode / subject"]
    B["planner.js saves profile<br/>storage.js"]
    C["results.html loads saved profile"]
    D["POST /api/profile/submit"]
    E["server.py normalize_profile()"]
    F["POST /api/pathways/generate"]
    G["ReasoningEngine.build_routes()"]
    H["DataStore reads routes + requirements + evidence"]
    I["Evaluate each route<br/>qualification + grade + English + subject + campus + mode"]
    J["Generate status / gap list / why chain"]
    K["best_recommendation() + build_graph_payload()"]
    L["Return routes + graph + summary"]
    M["app.js renders graph and selects recommended route"]
    N["POST /api/routes/details"]
    O["RetrievalService.retrieve()"]
    P["Guardrails check evidence sufficiency"]
    Q{"LLM available?"}
    R["PromptBuilder + LlmService<br/>generate explanation / why chain / gap summary"]
    S["Fallback to rule-based explanation"]
    T["Render route details with citations"]

    A --> B --> C --> D --> E --> F --> G
    G --> H --> I --> J --> K --> L --> M --> N --> O --> P --> Q
    Q -- Yes --> R --> T
    Q -- No --> S --> T
```

## 3. Q&A / Comparison / Career Branches

```mermaid
flowchart LR
    subgraph QA["Q&A Branch"]
        QA1["User asks a question"]
        QA2["POST /api/qa"]
        QA3["build_routes() + best_recommendation()"]
        QA4["RetrievalService.retrieve(question)"]
        QA5["Guardrails"]
        QA6{"OpenAI available?"}
        QA7["PromptBuilder + LlmService"]
        QA8["Template / guarded fallback"]
        QA9["Answer + citations returned to app.js"]
        QA1 --> QA2 --> QA3 --> QA4 --> QA5 --> QA6
        QA6 -- Yes --> QA7 --> QA9
        QA6 -- No --> QA8 --> QA9
    end

    subgraph CMP["Scenario Comparison Branch"]
        C1["User changes grades / English / subject / campus / mode"]
        C2["POST /api/compare"]
        C3["build_routes(current profile)"]
        C4["build_routes(modified profile)"]
        C5["ComparisonService.compare()"]
        C6["Return diffs + summary"]
        C1 --> C2 --> C3 --> C4 --> C5 --> C6
    end

    subgraph CAR["Career Branch"]
        R1["careers.js loads saved profile"]
        R2["POST /api/careers"]
        R3["career_projection(profile)"]
        R4["CareerService.get_path(targetSubject)"]
        R5["Return headline / overview / roles / industries / skills / sources"]
        R1 --> R2 --> R3 --> R4 --> R5
    end
```

## 4. PPT Use Notes

- Slide title suggestion for diagram 1:
  `System Code Structure`
- Slide title suggestion for diagram 2:
  `Main Program Workflow`
- Slide title suggestion for diagram 3:
  `Interaction Flows for Q&A, Comparison and Career Modules`

- One-sentence explanation for diagram 1:
  `The system is organized as a layered architecture linking frontend pages, backend services, and structured official data.`

- One-sentence explanation for diagram 2:
  `The main workflow begins with student-profile normalization, continues through rule-based route generation, and ends with evidence-grounded route explanation.`

- One-sentence explanation for diagram 3:
  `On top of the core pathway engine, the system extends into question answering, scenario comparison, and subject-based career recommendation.`
