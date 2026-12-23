# Security

BatesPosture uses your webcam, so please report anything that could expose the
picture, the posture data or the computer it runs on.

Report it privately through
[GitHub's security advisories](https://github.com/wtbates99/batesposture/security/advisories/new)
rather than in a public issue. Only the latest release gets fixes.

## Check a download

Release files are built by GitHub Actions from this repository. With the
[GitHub CLI](https://cli.github.com), confirm that yours is one of them:

```bash
gh attestation verify BatesPosture-mac.dmg --repo wtbates99/batesposture
```

`SHA256SUMS.txt` in each release lists the checksums.
