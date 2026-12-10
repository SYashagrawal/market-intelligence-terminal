# V1.9 local test report

Base reconstructed from original V1.1 full archive plus V1.2 through V1.8.1 updates in chronological order. No private GitHub checkout or Render instance was modified. V1.9 adds new tests to 134 existing cases.

Test commands: `python -m pytest -q --disable-warnings`, `python -m compileall -q app`, `node --check app/static/app.js`.

Coverage: prior regressions; UTC closed 3m aggregation and gaps; mirrored LONG/SHORT exhaustion veto; independent LONG/SHORT synthetic setup plus opposing trend, volume, trigger, wide and newly formed swing, drift, news, stale history, kill switch and weak-score rejection; shared risk limits; opt-in and duplicate paper entry protection; stale paper quote rejection; protected paper endpoint; deterministic replay of both new research policies. Tests use local synthetic or mocked data; no claim of live market profitability or signal frequency.

See UPDATE_V1.9.md for limitations, installation and validation steps.

Final local result:

```text
........................................................................ [ 44%]
........................................................................ [ 88%]
..................                                                       [100%]
162 passed in 3.85s
```

Python compilation and JavaScript syntax: passed.
