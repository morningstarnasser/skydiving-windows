# Security

Skydiving Windows can click and type on your PC and sends screenshots to the model you choose. Problems in that area are taken seriously.

## Reporting a problem

Please do not open a public issue for a security problem. Use GitHub's private reporting instead: on the repository page, open **Security**, then **Report a vulnerability**. Only the maintainer sees the report.

Helpful in a report:

- the version (the release you installed, or the commit if you run from source),
- what you did and what happened, step by step,
- what an attacker could gain from it.

This is a one-person open-source project without a guaranteed response time. Reports are read and answered as soon as possible.

## What counts

- A way to make the assistant act on text it reads on the screen or in a file as if you had asked for it.
- A way around the review pause, the pause when you take over, or the "may click and type" switch.
- Files written or read outside the folders described in the README under "Privacy and safety".
- Keys, memory or screenshots leaving the PC to anywhere other than the model endpoint you configured.
- Problems in the setup or the uninstaller.

A model misreading the screen and clicking the wrong thing is a known limit, described in the README, and belongs in a normal issue.

## Supported versions

Only the latest release gets fixes.

## The setup file

`SkydivingWindows-Setup.exe` is not code-signed. Each release lists the SHA-256 of the file; compare it before you run the setup.
