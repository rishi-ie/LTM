# MOTH-GRQ-3

Final panel-integrity successor. It reuses the unchanged frozen GRQ-1
reasoning engine and adds two admission laws:

1. Turn and checkpoint objects must use the exact registered schema.
2. A separate symbolic fixed-point oracle must reproduce every sealed expected
   checkpoint disposition before the panel is admitted.

This prevents the malformed out-of-band `operation: forget` representation
that caused the four GRQ-2 counterexamples.
