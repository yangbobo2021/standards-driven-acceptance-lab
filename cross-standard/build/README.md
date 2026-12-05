# Deterministic ZIP demo v1

Run `python3 build.py <new-output-directory>` to build versions 1.0 and 2.0 of a synthetic Python temperature-conversion library. The build sets the ZIP entry timestamp and selects exactly one top-level parameter, `release` (string). The ZIP and its in-toto Statement are emitted together in the selected release directory. No third-party dependencies are downloaded. Build L1 evidence in this lab is unsigned.
