import { forward } from "../../../../lib/gateway";

async function handler(
  request: Request,
  { params }: { params: Promise<{ path: string[] }> },
) {
  return forward(request, (await params).path);
}
export { handler as GET, handler as POST, handler as PATCH, handler as DELETE };
