import { access } from "./lib/access";
export function proxy(request: Request) {
  return access(request);
}
export const config = {
  matcher: ["/", "/chats/:path*", "/materials", "/analytics", "/reports"],
};
