# Registry distribution

The GitHub prerelease provides the current public installation artifacts. The registry workflows accept only an existing release tag and run from the first-party `main` branch. The package workflow compares the downloaded assets to the public release manifest before passing them to the selected publisher. It then attempts a clean, anonymous installation in a separate job. [GitHub prerelease](https://github.com/saifmodan2006/FinTessera/releases/tag/v0.5.1)

## PyPI

In PyPI's publishing settings, create a pending publisher for `fintessera`. Set Owner to `saifmodan2006`, Repository to `FinTessera`, Workflow to `publish-packages.yml`, and Environment to `pypi`. If the project already exists under your account, configure its Trusted Publisher instead. Then dispatch **Publish signed-in registry packages** on `main` with `pypi` and the release tag. [PyPI publisher settings](https://pypi.org/manage/account/publishing/) · [PyPI instructions](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

## npm

The first publication needs an authenticated npm maintainer with authority for the package name. The v0.5.1 SDK tarball contains the required `repository.url` metadata. Once npm assigns you the package, add a GitHub Actions trusted publisher with owner `saifmodan2006`, repository `FinTessera`, workflow `publish-packages.yml`, and environment `npm`. Allow direct publication if you intend to dispatch the included publishing job. [npm instructions](https://docs.npmjs.com/trusted-publishers/)

## GitHub Container Registry

Dispatch **Publish verified release container** on `main` with the public release tag. The job builds from that tag and checks the installed CLI, skills, seeded trial balance and stdio MCP before pushing the versioned image to the repository owner's namespace. GitHub creates the first package as private. Change its visibility in the package settings, then verify a pull and demo with no GitHub credentials. [Container registry instructions](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)

The first workflow dispatch passed the image build and smoke checks. GHCR denied the manifest push, and an anonymous inspection found no public image. The package owner needs to verify write access for this repository and namespace before retrying publication. [Workflow evidence](https://github.com/saifmodan2006/FinTessera/actions/runs/47674415677)

## MCP and skills directories

The official MCP Registry requires a verified namespace and a supported published package or remote endpoint. Use the GitHub namespace `io.github.saifmodan2006/fintessera` after a supported distribution is public. Glama accepts submissions from public repositories. External directories each have their own owner sign-in and submission steps. [Official Registry requirements](https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/server-json/official-registry-requirements.md) · [Glama FAQ](https://glama.ai/mcp/faq)

## GitHub Marketplace

The FinTessera verification action is usable from the repository. Marketplace requires a standalone public action repository with root action metadata and the account owner's Marketplace Developer Agreement. [Publication requirements](https://docs.github.com/en/actions/how-tos/create-and-publish-actions/publish-in-github-marketplace)
