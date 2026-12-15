# Step 61: DMA results table, DMA export, IRO popover, Word tables (review cluster B)

**Read first:** `CLAUDE.md`, `SPEC.md` 5.2 and 5.12. Plan approved by the owner on 15 December 2026 (review points 1, 2 and 3).
**Model:** Sonnet (screens and exports; no new rules).

## In scope
1. IRO help in an information icon (`patterns/info.html`, a `details` element, works without JavaScript). The type of
   each IRO in bold in the list (*Impact:*, *Risk:*, *Opportunity:*).
2. Result page: the matrix stays; a management table per topic (`materiality/report.py`): scores, the side that reaches the
   threshold, the conclusion (the rule of SPEC 5.2), IRO counts, applies to.
3. Download of the results in Excel (Summary, Results, Matrix, IROs) and Word (table, matrix table, justification and IROs).
   Group roles that may read the DMA; logged as export.
4. Sustainability statement: numbers, policies, actions, targets, DMA results and IROs as Word tables
   (`core/docx_tables.py`: shaded header that repeats, unit column, figures aligned right).

## Done-criteria
- [x] Tests: `tests/test_step61_dma_exports.py`; `tests/test_statement_docx.py` reads table cells too.
- [x] Texts in `src/locale/en.json`; SPEC v0.67.
