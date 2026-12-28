// Addresses of the virtual power plant. Kept apart from the pages so that the entry file can test an address without loading them.
export const ROUTES = ["/", "/platform", "/research", "/about", "/operator", "/forecast", "/fleet", "/operator/event", "/dispatch", "/settlement", "/scenarios"] as const;
export type Route = (typeof ROUTES)[number];
export const routeOf = (path: string) => (path === "/index.html" ? "/" : path.length > 1 ? path.replace(/\/$/, "") : path);
export const isVpp = (path: string) => (ROUTES as readonly string[]).includes(routeOf(path));
