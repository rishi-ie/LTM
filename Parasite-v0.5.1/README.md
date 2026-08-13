# Parasite v0.5.1 signed-energy optimizer

This package is the reconstructed, standalone v0.5.1 optimizer reference.
It implements signed atoms and factors, monotonic synchronous fixed-point
optimization, four request-local policy controls, and independent replay.

It is not a complete text compiler or a complete end-to-end Parasite runtime.
The canonical integration is the optimizer component only, under
`signed_energy_v0_5_1`; the existing compiler, field store, and decoder remain
the compatibility lanes.
