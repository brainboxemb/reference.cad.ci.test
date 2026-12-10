# Independent acceptance plan

Reference candidate: [f654a9137a42bd1acfae7b829e3942200a8ea8e8](https://github.com/brainboxemb/reference.cad.ci/tree/f654a9137a42bd1acfae7b829e3942200a8ea8e8). This is a candidate pin, not a released dependency. The initial workflow checks the pin through the committed configuration and runs independent pure policy tests; it does not use a privileged token.

| Gate | Expected behavior | Initial status |
|---|---|---|
| A01 | Allowed branch pairs and exact strategies | Candidate unit checks |
| A02 | Denied exp→main, unknown and generated refs | Candidate unit checks |
| A03 | Cleanup pure eligibility, fork and open PR protection | Candidate unit checks |
| A04 | Recreated/newer branch retained, exact-head deletion, pagination | NOT VERIFIED |
| A05 | Draft/Ready/Permanent, exact SHA, authorization, failed check | NOT VERIFIED |
| A06 | Live squash, permanent merge and conflict recovery | NOT VERIFIED |
| A07 | Live automatic and manual cleanup, repeated sweeps | NOT VERIFIED |
| A08 | MAIN/TEST/DEV/EXP evidence and independent publication | NOT VERIFIED |
| A09 | Hugo desktop/mobile light/dark, routes, links and failure isolation | NOT VERIFIED |
| A10 | Performance and release/pin behavior | NOT VERIFIED |

The independent test cases in tests/test_reference_policy.py exercise A01–A03 only. Record exact workflow source and candidate revision with outcomes. No write-capable test is enabled.
