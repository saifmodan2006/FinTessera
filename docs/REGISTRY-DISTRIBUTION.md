# Registry distribution

The GitHub prerelease provides the public v0.11.1 installation artifacts. The registry workflows accept only an existing release tag and run from the first-party `main` branch. The package workflow compares downloaded assets to the public release manifest before publishing and attempts a clean, anonymous installation in a separate job. [GitHub prerelease](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.11.1)

## PyPI

In PyPI's publishing settings, create a pending publisher for `fintessera`. Set Owner to `saifmodan2006`, Repository to `FinTessera`, Workflow to `publish-packages.yml`, and Environment to `pypi`. If the project already exists under your account, configure its Trusted Publisher instead. Then dispatch **Publish signed-in registry packages** on `main` with `pypi` and the release tag. [PyPI publisher settings](https://pypi.org/manage/account/publishing/) · [PyPI instructions](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

## npm

The first publication needs an authenticated npm maintainer with authority for the package name. The v0.5.1 SDK tarball contains the required `repository.url` metadata. Once npm assigns you the package, add a GitHub Actions trusted publisher with owner `saifmodan2006`, repository `FinTessera`, workflow `publish-packages.yml`, and environment `npm`. Allow direct publication if you intend to dispatch the included publishing job. [npm instructions](https://docs.npmjs.com/trusted-publishers/)

## GitHub Container Registry

Dispatch **Publish verified release container** on `main` with the public release tag. The job builds from that tag and checks the installed CLI, skills, seeded trial balance and stdio MCP before pushing the versioned image to the repository owner's namespace. GitHub creates the first package as private. Change its visibility in the package settings, then verify a pull and demo with no GitHub credentials. [Container registry instructions](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)

The initial manifest push was denied after successful registry login. A subsequent dispatch published 0.5.1 into the existing public package. The v0.6.0 dispatch also succeeded. A separate, unauthenticated hosted runner pulled the published amd64 image and verified the synthetic CLI, read-only stdio MCP and skill installation. [GHCR package](https://github.com/saifmodan2006/FinTessera/pkgs/container/fintessera) · [Publication and anonymous smoke](https://github.com/saifmodan2006/FinTessera/actions/runs/47688970270)

```sh
docker pull ghcr.io/saifmodan2006/fintessera:0.11.1
```

The 0.11.1 image passed anonymous pull and runtime verification at digest `sha256:ef9436d3731d7461b553cd81cddd957fd7a2bad8dc6cc8103cd5e214341cedcf`. [0.11.1 GHCR verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48754376368)

The 0.11.0 image passed an anonymous pull and runtime check at digest `sha256:6cfc396b28654b35f308144c5daea828b5b18f72ebed530fa419a99679d081cb`. [0.11.0 GHCR verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48741615427)

The 0.10.0 image passed an anonymous pull and runtime check at digest `sha256:50bb7351ec21cbfe3232581aee1bc43e81d324392a372f2e1f53ee548608f4c8`. [0.10.0 GHCR verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48616355569)

The 0.9.0 image passed a separate anonymous pull and runtime check. [0.9.0 GHCR verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48543954999) · [0.8.0 GHCR verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48531896471)

## MCP and skills directories

The Docker demo for the official MCP Registry starts with synthetic books, uses no credentials, and exposes only the read catalog. Its workflow verifies the public container using an anonymous pull and the official MCP client before attempting GitHub OIDC publication. Glama accepts submissions from public repositories. External directories each have their own owner sign-in and submission steps. [Official Registry requirements](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/official-registry-requirements.md) · [Glama FAQ](https://glama.ai/mcp/faq)

The 0.8.0 entry is active and points to `ghcr.io/saifmodan2006/fintessera:0.8.0-mcp`. The anonymous container test checked its 24-tool read catalog and synthetic trial balance before publication. [Active MCP Registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.saifmodan2006%2Ffintessera/versions/0.8.0) · [Registry verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48532167289)

The v0.9.0 entry points to `ghcr.io/saifmodan2006/fintessera:0.9.0-mcp`. Its image digest is `sha256:a96a5aab43208d87da047b37ffc1054b1c8db0a51a2f394838a408f8b0573b31`. The anonymous smoke verified all 27 readers and the exact synthetic trial balance. [Active v0.9.0 registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.saifmodan2006%2Ffintessera/versions/0.9.0) · [Registry verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48544276349)

The v0.10.0 entry points to `ghcr.io/saifmodan2006/fintessera:0.10.0-mcp`. Its image digest is `sha256:25d8b7263905bd828c652446c89c0de4d4525b03aceb7d61e487b03723b81d5b`. The anonymous smoke verified all 32 readers and the exact synthetic trial balance. [Active v0.10.0 registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.saifmodan2006%2Ffintessera/versions/0.10.0) · [Registry verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48616650047)

The v0.11.0 entry points to `ghcr.io/saifmodan2006/fintessera:0.11.0-mcp`. Its image digest is `sha256:878bedda38ad7309733981e59b5af82f448ca277dee67829f0adda11d48b0c6d`. The anonymous smoke verified all 33 readers and the exact synthetic trial balance. [Active v0.11.0 registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.saifmodan2006%2Ffintessera/versions/0.11.0) · [Registry verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48741933314)

The v0.11.1 entry points to `ghcr.io/saifmodan2006/fintessera:0.11.1-mcp`. Its image digest is `sha256:72b545106f52c9b20e18b36a110b4a05dc1755065b959a4245fa989b15d7cd5f`. The anonymous smoke verified all 33 readers and the exact synthetic trial balance. [Active v0.11.1 registry entry](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.saifmodan2006%2Ffintessera/versions/0.11.1) · [Registry verification](https://github.com/saifmodan2006/FinTessera/actions/runs/48754685463)

## GitHub Marketplace

The released standalone verification action can be referenced by repository and tag. To list it, open its root `action.yml` on GitHub and follow the Release Action banner. The owner must accept the Marketplace Developer Agreement if GitHub prompts for it and choose the listing category. [Released action](https://github.com/saifmodan2006/fintessera-verify-action/releases/tag/v0.1.0) · [Publication requirements](https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace)
