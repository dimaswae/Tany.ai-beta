# Tany.AI — Generic Workflow Architecture & Registry (Milestone 4.4)

## Architecture

```text
START -> initialize (DEFAULT_REGISTRY.resolve_workflow)
           ├── "planner_gathering" -> lookup wf = DEFAULT_REGISTRY.get(workflow_id)
           │                          delegate wf.extractor() & gather_information(wf.field_specs)
           │                          (or report unavailable / ambiguous without routing to KP)
           └── "agent"             -> existing RAG tool-calling loop
```

## Module Responsibilities

- `planner/workflows/base.py`: `WorkflowDefinition` frozen dataclass (`workflow_id`, `display_name`, `description`, `category`, `activation_phrases`, `field_specs`, `extractor`, `available`, `metadata`). Zero KP-specific fields.
- `planner/workflows/registry.py`: `WorkflowRegistry` (`register`, `get`, `list_all`, `is_available`, `resolve_workflow`). Rejects duplicate IDs. Unknown/unimplemented topics (e.g., `krs`, `cuti`, `skripsi`) return `unavailable`; general requests (e.g., `"lulus tepat waktu"`) return `ambiguous`; academic questions return `none` (routed to RAG). Never silently falls back to KP.
- `planner/workflows/kp.py`: `KP_WORKFLOW` registering the existing KP implementation (`KP_FIELD_SPECS`, `extract_kp_fields`, `_ACTIVATION_PHRASES`).
- `planner/workflows/__init__.py`: `DEFAULT_REGISTRY` with only `KP_WORKFLOW` registered.
- `agent/graph/nodes.py`: decoupled from `planner.extractor` and `planner.kp_context`; dispatches dynamically through `DEFAULT_REGISTRY` and stores `workflow_id` in `planner_state`.

## Adding a Future Workflow

1. Create `planner/workflows/<name>.py` defining a `WorkflowDefinition` with its own `field_specs` and `extractor`.
2. Register it in `planner/workflows/__init__.py` via `DEFAULT_REGISTRY.register(<WORKFLOW>)`.
3. No changes required in `agent/graph/nodes.py` or `planner/gathering.py`.

## Known Limitations

- Only `kp` is implemented and registered (`information_gathering_only`).
- No eligibility rules, readiness assessment, task generation, or timeline generation yet.
- `planner_cancel` / `planner_resume` phrases remain in `planner/intent.py`.
