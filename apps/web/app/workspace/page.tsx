import Workspace from "./workspace";

export default async function Page({ searchParams }: {searchParams: Promise<{demo?: string}>}) {
  const params = await searchParams;
  return <Workspace demo={params.demo === "1"} />;
}
