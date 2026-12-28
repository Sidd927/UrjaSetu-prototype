import { useEffect, useRef } from "react";
import "../styles/landing.css";
import { Engineering, FinalCta, Footer, Hero, LandingNav, Safety } from "./Closing";
import { HowItWorks } from "./HowItWorks";
import { LivePreview } from "./LivePreview";
import { Results } from "./Results";
import { Problem, Reframe } from "./Story";

export function Landing() {
  const heroRef = useRef<HTMLElement>(null);
  useEffect(() => { document.title = "UrjaSetu · The battery is already there. The intelligence isn't."; }, []);
  return (
    <div className="landing">
      <a href="#main" className="skip">Skip to content</a>
      <LandingNav heroRef={heroRef} />
      <main id="main">
        <Hero heroRef={heroRef} />
        <Problem />
        <Reframe />
        <HowItWorks />
        <LivePreview />
        <Engineering />
        <Results />
        <Safety />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
