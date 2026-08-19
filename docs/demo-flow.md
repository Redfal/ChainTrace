# Portfolio demo flow

This is a short end-to-end manual integration check:

1. Start the backend and frontend.
2. In **Run Pipeline**, choose `Hallucination fixture`.
3. Run it and open the trace.
4. Inspect the extraction span and its grounding validator.
5. Diagnose the trace.
6. Confirm the diagnosis with corrected output:

```json
{
  "amounts": ["$10,500"]
}
```

7. Open **Evaluations** and confirm a case was created.
8. Open **Regression** and run the suite.
9. Open **Dashboard** to inspect actual trace and regression metrics.

For a clean run, use `Normal invoice`. For multi-currency validation, use `Multi-currency invoice`.
