# SYNTHETIC interface source — not scientific evidence

This document defines only a synthetic interface example for testing the Skill. It is not an official case, an experimental recommendation, or evidence for a real apparatus.

## Preparation stage

The synthetic feed reservoir has an `outlet` and a `return` interface. Its outlet is physically connected to the synthetic pump inlet; this assembly statement does not itself specify material direction. The synthetic pump is step 1 and has `inlet`, `outlet`, and `control` interfaces. The synthetic controller sends a control signal to the pump control interface.

## Reaction and collection stage

The synthetic pump outlet sends material to the synthetic reactor inlet. The synthetic reactor is step 2 and has `inlet`, `product`, and `recycle` interfaces. Its product interface sends material to the synthetic collector inlet. The synthetic collector is step 3. A synthetic return stream goes from the reactor recycle interface back to the feed reservoir return interface.

No numerical settings, real materials, scientific validity claims, or additional connections are defined.
