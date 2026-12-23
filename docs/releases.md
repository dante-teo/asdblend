# npm releases

[GitHub Actions](https://github.com/dante-teo/asdblend/actions/workflows/npm.yml) tests pull requests and pushes to main without publishing. The verification job checks the Blender download against a pinned SHA-256, runs the integration suite, packs the CLI, runs an npm dry run and exercises the installed archive in a temporary project.

## Publish a version

1. Update the version in package.json on main. Run `pnpm test` and wait for the corresponding CI check to pass.
2. Push a tag matching that version exactly, for example `v0.1.0` for version `0.1.0`. Alternatively run the npm workflow on main and enable **Publish the tested package from main to npm**. Use only one trigger per version.
3. Check the publish job. It downloads the archive from the same run, publishes it publicly with provenance and checks the registry SHA-512 integrity against the archive. Confirm `pnpm view asdblend version` after publishing.

If verification fails after upload, check the registry before retrying. Published versions cannot be reused. A manual run with the publish option unchecked only verifies the package.

## Authentication

For the initial release, use a short-lived npm granular write token that permits creating the package and bypasses interactive 2FA for publishing. Store it as the GitHub Actions repository secret `NPM_TOKEN`. Only the publish step receives it. Never commit a token or put one in a workflow input.

After the first release, configure [npm trusted publishing](https://docs.npmjs.com/trusted-publishers/) on the package for GitHub Actions, owner `dante-teo`, repository `asdblend`, workflow filename `npm.yml`, no environment, with publish permission. Remove the repository secret and revoke the bootstrap token. The publish job has the OIDC permission needed for short-lived GitHub authentication.
