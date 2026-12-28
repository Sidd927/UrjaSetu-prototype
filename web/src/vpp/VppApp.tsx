// The virtual power plant: public pages and the operator console. SIMULATED; engine and API in src/urjasetu/vpp.
import { lazy, Suspense, useEffect, type ComponentType } from "react";
import "@fontsource-variable/anek-latin/standard.css";
import "@fontsource-variable/anek-devanagari/standard.css";
import "./vpp.css";
import { Link, useLocation } from "../router";
import { GuideProvider } from "./Guide";
import { Landing } from "./pages/Landing";
import { Shell } from "./Shell";
import { isVpp, routeOf, type Route } from "./routes";
import { VppProvider } from "./store";
import { Loading, PageHead } from "./ui";

const Neighbourhood = lazy(() => import("./pages/Neighbourhood").then((m) => ({ default: m.Neighbourhood })));
const Forecast = lazy(() => import("./pages/Forecast").then((m) => ({ default: m.Forecast })));
const Fleet = lazy(() => import("./pages/Fleet").then((m) => ({ default: m.Fleet })));
const EventPlan = lazy(() => import("./pages/EventPlan").then((m) => ({ default: m.EventPlan })));
const Dispatch = lazy(() => import("./pages/Dispatch").then((m) => ({ default: m.Dispatch })));
const Settlement = lazy(() => import("./pages/Settlement").then((m) => ({ default: m.Settlement })));
const Scale = lazy(() => import("./pages/Scale").then((m) => ({ default: m.Scale })));
const Platform = lazy(() => import("./pages/Platform").then((m) => ({ default: m.Platform })));
const Research = lazy(() => import("./pages/Research").then((m) => ({ default: m.Research })));
const About = lazy(() => import("./pages/About").then((m) => ({ default: m.About })));

const PAGES: Record<Route, readonly [ComponentType, string, boolean]> = {
  "/": [Landing, "Virtual power plant for one neighbourhood", false],
  "/platform": [Platform, "How it works", false],
  "/research": [Research, "Research", false],
  "/about": [About, "About and limits", false],
  "/operator": [Neighbourhood, "Neighbourhood", true],
  "/forecast": [Forecast, "Forecast", true],
  "/fleet": [Fleet, "Homes", true],
  "/operator/event": [EventPlan, "Event plan", true],
  "/dispatch": [Dispatch, "Dispatch", true],
  "/settlement": [Settlement, "Settlement", true],
  "/scenarios": [Scale, "Compare evenings and sizes", true],
};

const LOST = [Lost, "Nothing at this address", false] as const;
function Lost() {
  return <div className="v-wrap v-page"><PageHead title="Nothing at this address."><p><Link to="/">Go to the UrjaSetu home page</Link> or <Link to="/operator">open the operator console</Link>.</p></PageHead></div>;
}

export function VppApp() {
  const { path } = useLocation();
  const [Page, title, inConsole] = isVpp(path) ? PAGES[routeOf(path) as Route] : LOST;
  useEffect(() => { document.title = `${title} | UrjaSetu${inConsole ? " (simulation)" : ""}`; }, [title, inConsole]);
  return (
    <VppProvider>
      <GuideProvider>
        <Shell console={inConsole}><Suspense fallback={<div className="v-wrap"><Loading what="the page" /></div>}><Page /></Suspense></Shell>
      </GuideProvider>
    </VppProvider>
  );
}
