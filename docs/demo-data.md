# Demo data

`make demo` (`manage.py load_demo`, code in `src/core/demo_data.py`) fills an empty database for testing by hand.
It is not part of the test fixture and not used by other tests (`tests/test_demo.py` tests only the demo itself).

- **Group:** *Demo Industrial Group*, 2 sub-consolidations (Manufacturing, Trade), 3 entities, all in the Netherlands
  with EUR. The official factor files have a location-based and a gas factor only for NL, so entities in other countries
  would show *factor missing* on most lines.
- **Users:** group admin, group reviewer, auditor, and per entity one manager and one user. One password for all
  (`Demo-Only-Password-2026`); the command prints the authenticator keys.
- **DMA:** every sub-topic scored 4 / 4, so everything is material, with one impact and one risk as examples per topic. Approved.
- **Group start questions:** all switched on (high climate impact, makes and uses substances, non-employees material,
  not all paid an adequate wage), so every conditional question is asked. Two key materials (E5) and three pollutants (E2) are listed.
- **Data request:** started. Every question of every entity (and every site and kind) has a fictional value, saved through
  the same service as the screens (audit trail, `Demo data (fictional)` as source). Parts are never more than the whole.
  A few cells are *estimated* or *not applicable*, with a reason, to show those labels.
- **Scope 3:** the proposed list is loaded and each entity has 12 purchase lines. **A calculation run is done.**
- **Not done on purpose:** nothing is submitted, so submit, reopen and review can be tested. The group disclosure text
  (policies, actions, targets, narratives) and the phase-in choice are not filled.
- **Known:** lines for heating oil, coal, other fuels and cooling show *factor missing*: those factors are not in the
  official files, and the tool never invents a factor.
- All values are fictional and made by hand. No AI was used to calculate anything.
