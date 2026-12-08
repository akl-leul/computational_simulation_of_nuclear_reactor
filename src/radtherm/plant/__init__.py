"""Lumped-parameter model of a generic educational 4-loop PWR (v2.0 Power Plant add-on).

Pure Python + NumPy / SciPy: never imports Qt, Panda3D, PyVista, matplotlib, the interface, the
visualization or the services. Its only link to the v1 core is the hot-channel adapter, which
uses the public solver / config / domain API.

*Generic educational PWR — simplified model — not for operator training or safety analysis.*

Owner: Geleta S. Jarso (kinetics, core) · Imran N. Abajebal (RCS, secondary) · Mulisa T. Chali
(integrator, verification, scenarios).
"""
