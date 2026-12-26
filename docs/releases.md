# Homebrew releases

[GitHub Actions](https://github.com/dante-teo/asdblend/actions/workflows/release.yml) verifies pushes to main, pull requests and manual runs. Only a matching version tag publishes a GitHub Release. The archive contains compiled JavaScript, Blender helpers, documentation, examples and the Agent Skill. The Node project is private to prevent registry publishing.

1. Update the version in package.json. Follow the [local verification steps](compatibility.md#reproduce-the-verification), including the paired benchmarks and isolated skill installation. Merge the tested changes into main.
2. Tag the commit with the exact version prefixed by v and push that tag. The workflow tests the archive outside the checkout using real Blender and publishes the tested archive with SHA256SUMS.
3. After the release succeeds, run `gh workflow run asdblend.yml -R dante-teo/homebrew-tap -f version=0.3.0` with the new version. This separate promotion step lets the tap use its own GitHub token. No cross-repository secret is needed.
4. Check the tap workflow, then run `brew update`, install or upgrade `dante-teo/tap/asdblend`, and run `brew test dante-teo/tap/asdblend` and `asdblend doctor`.

Use a new version for corrections. Do not replace a published archive referenced by a formula checksum.
