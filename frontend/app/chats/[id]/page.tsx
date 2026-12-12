import Notebook from "../../../components/Notebook";
export default async function ChatPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <Notebook key={id} id={id} />;
}
