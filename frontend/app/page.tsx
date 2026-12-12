"use client";
import Notebook from "../components/Notebook";
import { useWorkspace } from "../components/Shell";
export default function Home() {
  const { reset } = useWorkspace();
  return <Notebook key={reset} />;
}
