# Step 88: menu and start page per level

SPEC 8 (v0.90).

- Menu of an entity with its own DMA (`Entity.own_dma`) gets the link *DMA of this entity*, only when the user may view it (`Action.VIEW_DMA`).
- The sub-holding menu already links to its own DMA and to the data request (steps 83, 85, 87).
- The start page of a DMA scope shows where the sub-holding stands: its DMA status, whether the data request is started, and its open-on date and deadline.
- Read only; the server keeps deciding who may open what.

Tests: `tests/test_step88_menu_start.py`.
