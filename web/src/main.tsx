import { MotionConfig } from "motion/react";
import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/barlow/400.css";
import "@fontsource/barlow/500.css";
import "@fontsource/barlow/600.css";
import "@fontsource/barlow-condensed/500.css";
import "@fontsource/barlow-condensed/600.css";
import "@fontsource/instrument-serif/400.css";
import "@fontsource/instrument-serif/400-italic.css";
import "@fontsource/noto-sans-devanagari/400.css";
import "./styles/system.css";
import { useLocation } from "./router";

// The product: the virtual power plant (SIMULATION), its public pages and the operator console. docs/vpp/.
const Vpp = lazy(() => import("./vpp/VppApp").then((m) => ({ default: m.VppApp })));
// Home page of the reliability workbench, the product before this one. Kept at /research/workbench.
const WorkbenchHome = lazy(() => import("./home/Home").then((m) => ({ default: m.Home })));

// The simulator (Recharts + 11 views) loads only when /app is opened.
const Simulator = lazy(() => import("./App").then((m) => ({ default: m.App })));
// The flex lab (Phase 2 prototype, SIMULATION) loads only when /flex is opened.
const Flex = lazy(() => import("./flex/FlexView").then((m) => ({ default: m.FlexView })));
// The transformer watch-list (Phase 4 prototype, SIMULATION) loads only when /watchlist is opened.
const Watchlist = lazy(() => import("./watchlist/WatchlistView").then((m) => ({ default: m.WatchlistView })));
// The inspection-priority workbench (Phase 5 prototype, SYNTHETIC) loads only when /earlywarning is opened.
const EarlyWarning = lazy(() => import("./earlywarning/EarlyWarningView").then((m) => ({ default: m.EarlyWarningView })));
// The reliability investigation workbench (inv-1.0, SYNTHETIC fixture), docs/workbench/00.
const Workbench = lazy(() => import("./workbench/WorkbenchView").then((m) => ({ default: m.WorkbenchView })));
// The Stage 5M landing page (household-battery proposition), kept unchanged at /stage5m as a historical record.
const Landing = lazy(() => import("./landing/Landing").then((m) => ({ default: m.Landing })));

function Boot() {
  return (
    <div className="boot ink" role="status">
      <span className="spinner" aria-hidden="true" /> Loading
    </div>
  );
}

function Root() {
  const { path } = useLocation();
  const isApp = path === "/app" || path.startsWith("/app/");
  const isFlex = path === "/flex" || path === "/flex/";
  const isWatch = path === "/watchlist" || path === "/watchlist/";
  const isEarly = path === "/earlywarning" || path === "/earlywarning/";
  const isWorkbench = path === "/workbench" || path === "/workbench/";
  const isWorkbenchHome = path === "/research/workbench" || path === "/research/workbench/";
  const isStage5m = path === "/stage5m" || path === "/stage5m/";
  return (
    <MotionConfig reducedMotion="user">
      {isApp ? <Suspense fallback={<Boot />}><Simulator /></Suspense>
        : isFlex ? <Suspense fallback={<Boot />}><Flex /></Suspense>
        : isWatch ? <Suspense fallback={<Boot />}><Watchlist /></Suspense>
        : isEarly ? <Suspense fallback={<Boot />}><EarlyWarning /></Suspense>
        : isWorkbench ? <Suspense fallback={<Boot />}><Workbench /></Suspense>
        : isStage5m ? <Suspense fallback={<Boot />}><Landing /></Suspense>
        : isWorkbenchHome ? <Suspense fallback={<Boot />}><WorkbenchHome /></Suspense>
        : <Suspense fallback={<Boot />}><Vpp /></Suspense>}
    </MotionConfig>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><Root /></StrictMode>);
