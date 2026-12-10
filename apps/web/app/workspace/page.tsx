import Workspace from "./workspace";

export default async function Page({ searchParams }: {searchParams: Promise<{demo?: string; oidc?: string}>}) {
  const params = await searchParams;
  return <Workspace demo={params.demo === "1"} oidcFailed={params.oidc === "failed"} />;
}
