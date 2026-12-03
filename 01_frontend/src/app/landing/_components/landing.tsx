"use client";

import { useAuth } from "@clerk/nextjs";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";
import "lenis/dist/lenis.css";
import Link from "next/link";
import { useEffect, useRef } from "react";
import type { GavelPose, GavelScene } from "./gavel-scene";
import { Split } from "./split";

const NAVY = { "--lp-bg": "rgb(18, 27, 48)", "--lp-fg": "rgb(243, 243, 236)" };
const BONE = { "--lp-bg": "rgb(243, 243, 236)", "--lp-fg": "rgb(18, 27, 48)" };

type FreePose = Pick<GavelPose, "x" | "y" | "rx" | "ry" | "rz" | "s">;

const HERO_POSE: FreePose = { x: 0.2, y: -0.42, rx: 0.2, ry: -0.5, rz: 0.72, s: 1 };
const STEP_POSES: FreePose[] = [
  { x: 0.56, y: -0.42, rx: 0.1, ry: 0.5, rz: 0.3, s: 0.8 },
  { x: 0.42, y: -0.3, rx: 0.35, ry: -0.7, rz: -0.45, s: 0.8 },
  { x: 0.78, y: -0.1, rx: 0.45, ry: 0.25, rz: 1.25, s: 0.8 },
  { x: 0.5, y: -0.4, rx: -0.1, ry: 2.5, rz: 0.15, s: 0.8 },
];
const AWAY_POSE: FreePose = { x: 2.7, y: 0.3, rx: 0.2, ry: -0.6, rz: 1.3, s: 0.8 };
const CLOSING_POSE: FreePose = { x: 0.66, y: -0.62, rx: 0.2, ry: 0.3, rz: 0.55, s: 0.72 };

const STEPS = [
  {
    title: "Set your scope",
    text: "Choose Indiana and federal law, or federal law only, and the kind of issue you are dealing with.",
  },
  {
    title: "Describe what happened",
    text: "Write it in your own words. Jurix pulls out the facts, and you correct them before any law is searched.",
  },
  {
    title: "The law is retrieved",
    text: "Jurix searches the statutes and court opinions for your jurisdiction, using the facts you confirmed.",
  },
  {
    title: "Read a cited answer",
    text: "Plain language, a citation on every sentence, and each citation opens the exact passage it came from.",
  },
];

const LIMITS = [
  {
    title: "Checked before you see it",
    text: "Each answer is checked against its sources, and the report from that check is shown with the answer.",
    image: "/landing/stacks.jpg",
    caption: "Law Library stacks, Indiana Supreme Court",
  },
  {
    title: "Says when it cannot answer",
    text: "If the sources do not support an answer, Jurix tells you so and points you to legal aid.",
    image: "/landing/gallery.jpg",
    caption: "Courtroom gallery, Indiana Supreme Court",
  },
  {
    title: "Not a lawyer",
    text: "Jurix is not a lawyer. It cannot recommend what you should do or guarantee that a source is current.",
    image: "/landing/bench.jpg",
    caption: "The bench, Indiana Supreme Court",
  },
];

const BAND = "Save it as a matter — Upload a document and have it explained — ";

// Builds every scroll scene: the loader, the wordmark leaving, the gavel strike that turns the
// page from navy to bone, the four steps, the highlighted quote, and the closing arch. Returns
// the function that removes the listeners it added.
function buildScenes(root: HTMLElement, scene: GavelScene, lenis: Lenis): () => void {
  const pose = scene.pose;
  const select = gsap.utils.selector(root);
  const loader = select(".lp-loader")[0];
  const count = select(".lp-count")[0];
  const label = select(".lp-rail-label")[0];
  const steps = select(".lp-step");

  gsap.set(pose, { ...HERO_POSE, free: 1, strike: 0, lift: 1, block: 0, tilt: 0, shake: 0 });

  if (window.scrollY > 40) {
    gsap.set(loader, { display: "none" });
  } else {
    lenis.stop();
    const counter = { value: 0 };
    gsap.set(pose, { y: -2 });
    gsap
      .timeline({ onComplete: () => lenis.start() })
      .to(counter, {
        value: 100,
        duration: 1.3,
        ease: "power2.inOut",
        onUpdate: () => {
          count.textContent = String(Math.round(counter.value)).padStart(2, "0");
        },
      })
      .to(loader, { yPercent: -100, duration: 0.9, ease: "expo.inOut" })
      .set(loader, { display: "none" })
      .from(select(".lp-wordmark-inner"), { yPercent: 105, duration: 1.2, ease: "expo.out" }, "-=0.5")
      .to(pose, { y: HERO_POSE.y, duration: 1.5, ease: "expo.out" }, "<")
      .from(select(".lp-nav, .lp-rail"), { autoAlpha: 0, duration: 0.7 }, "-=0.8");
  }

  gsap
    .timeline({
      defaults: { ease: "none" },
      scrollTrigger: { trigger: select(".lp-hero-area")[0], start: "top top", end: "bottom bottom", scrub: 0.6 },
    })
    .fromTo(pose, { ...HERO_POSE }, { rx: 0.3, ry: 0.55, rz: 0.95, duration: 2.5, immediateRender: false }, 0)
    .to(select(".lp-wordmark .lp-char"), { yPercent: -115, duration: 1.4, stagger: 0.16, ease: "power2.in" }, 2.2)
    .to(select(".lp-corner"), { autoAlpha: 0, duration: 0.8 }, 2.2)
    .fromTo(
      pose,
      { strike: 0, free: 1, block: 0, tilt: 0, lift: 1 },
      { strike: 1, free: 0, block: 1, tilt: 0.34, duration: 2.3, ease: "power2.inOut", immediateRender: false },
      2.6,
    )
    .set(pose, { ...STEP_POSES[0] }, 5)
    .to(pose, { lift: 0, duration: 0.7, ease: "power4.in" }, 5.1)
    .fromTo(root, NAVY, { ...BONE, duration: 0.12, immediateRender: false }, 5.8)
    .fromTo(pose, { shake: 0 }, { shake: 1, duration: 0.06, immediateRender: false }, 5.8)
    .to(pose, { shake: 0, duration: 0.5 }, 5.86)
    .to(pose, { lift: 0.13, duration: 0.5, ease: "power2.out" }, 5.86)
    .fromTo(
      select(".lp-ring"),
      { scale: 0, autoAlpha: 0.9 },
      { scale: 1, autoAlpha: 0, duration: 1.3, ease: "power2.out" },
      5.8,
    )
    .fromTo(
      select(".lp-headline .lp-char"),
      { yPercent: 110 },
      { yPercent: 0, duration: 0.9, stagger: 0.03, ease: "power3.out" },
      5.9,
    )
    .fromTo(
      select(".lp-headline .lp-script"),
      { autoAlpha: 0, xPercent: -8 },
      { autoAlpha: 1, xPercent: 0, duration: 0.8, ease: "power2.out" },
      6.8,
    )
    .fromTo(select(".lp-lede"), { autoAlpha: 0, y: 24 }, { autoAlpha: 1, y: 0, duration: 0.8 }, 7.3)
    .to({}, { duration: 1.2 });

  gsap
    .timeline({
      defaults: { ease: "power1.inOut" },
      scrollTrigger: { trigger: select(".lp-steps-area")[0], start: "top bottom", end: "top top", scrub: 0.6 },
    })
    .fromTo(
      pose,
      { strike: 1, block: 1, tilt: 0.34, free: 0 },
      { strike: 0, block: 0, tilt: 0, free: 1, duration: 1, immediateRender: false },
    );

  const stepsTimeline = gsap.timeline({
    defaults: { ease: "power2.inOut" },
    scrollTrigger: { trigger: select(".lp-steps-area")[0], start: "top top", end: "bottom bottom", scrub: 0.6 },
  });
  steps.forEach((step, index) => {
    if (index > 0) {
      stepsTimeline
        .to(pose, { ...STEP_POSES[index], duration: 0.8 }, index - 0.4)
        .to(select(".lp-digits"), { yPercent: -25 * index, duration: 0.5 }, index - 0.25)
        .fromTo(step, { autoAlpha: 0, yPercent: 14 }, { autoAlpha: 1, yPercent: 0, duration: 0.4 }, index);
    }
    if (index < steps.length - 1) {
      stepsTimeline.to(step, { autoAlpha: 0, yPercent: -14, duration: 0.35 }, index + 0.65);
    }
  });
  stepsTimeline.to({}, { duration: 0.6 });

  gsap
    .timeline({
      scrollTrigger: { trigger: select(".lp-sources")[0], start: "top bottom", end: "top 30%", scrub: 0.6 },
    })
    .to(pose, { ...AWAY_POSE, duration: 1, ease: "power1.in" });

  gsap.fromTo(
    select(".lp-mark"),
    { backgroundSize: "0% 72%" },
    {
      backgroundSize: "100% 72%",
      stagger: 0.5,
      ease: "none",
      scrollTrigger: { trigger: select(".lp-quote")[0], start: "top 75%", end: "top 20%", scrub: true },
    },
  );

  select(".lp-reveal").forEach((element) => {
    gsap.from(element, {
      y: 40,
      autoAlpha: 0,
      duration: 1,
      ease: "power3.out",
      scrollTrigger: { trigger: element, start: "top 88%" },
    });
  });
  select(".lp-rise").forEach((element) => {
    gsap.from(element.querySelectorAll(".lp-char"), {
      yPercent: 110,
      duration: 0.9,
      stagger: 0.02,
      ease: "power3.out",
      scrollTrigger: { trigger: element, start: "top 85%" },
    });
  });

  select("[data-drift]").forEach((element) => {
    const distance = Number((element as HTMLElement).dataset.drift);
    gsap.fromTo(
      element,
      { y: distance },
      {
        y: -distance,
        ease: "none",
        scrollTrigger: { trigger: element.parentElement, start: "top bottom", end: "bottom top", scrub: true },
      },
    );
  });
  select(".lp-frame > img").forEach((image) => {
    gsap.fromTo(
      image,
      { yPercent: -14 },
      {
        yPercent: 0,
        ease: "none",
        scrollTrigger: { trigger: image.parentElement, start: "top bottom", end: "bottom top", scrub: true },
      },
    );
  });
  gsap.fromTo(
    select(".lp-band-track"),
    { xPercent: 0 },
    {
      xPercent: -40,
      ease: "none",
      scrollTrigger: { trigger: select(".lp-band")[0], start: "top bottom", end: "bottom top", scrub: 0.4 },
    },
  );

  gsap
    .timeline({
      scrollTrigger: { trigger: select(".lp-limits-area")[0], start: "top 80%", end: "top 30%", scrub: true },
    })
    .fromTo(root, BONE, { ...NAVY, ease: "none", immediateRender: false });

  const limits = select(".lp-limit");
  const limitTexts = select(".lp-limit-text");
  const limitImages = select(".lp-limit-image");
  const limitsTimeline = gsap.timeline({
    defaults: { ease: "power2.inOut" },
    scrollTrigger: { trigger: select(".lp-limits-area")[0], start: "top top", end: "bottom bottom", scrub: 0.6 },
  });
  limitsTimeline.fromTo(
    select(".lp-limit-image img"),
    { scale: 1.25 },
    { scale: 1, duration: limits.length, ease: "none" },
    0,
  );
  limits.forEach((limit, index) => {
    if (index > 0) {
      limitsTimeline
        .fromTo(
          limitImages[index],
          { clipPath: "inset(100% 0% 0% 0%)" },
          { clipPath: "inset(0% 0% 0% 0%)", duration: 0.6 },
          index - 0.3,
        )
        .fromTo(limit, { opacity: 0.2 }, { opacity: 1, duration: 0.4 }, index - 0.2)
        .fromTo(limitTexts[index], { autoAlpha: 0, y: 24 }, { autoAlpha: 1, y: 0, duration: 0.4 }, index)
        .to(select(".lp-limit-digits"), { yPercent: (-100 / limits.length) * index, duration: 0.5 }, index - 0.25);
    }
    if (index < limits.length - 1) {
      limitsTimeline
        .to(limit, { opacity: 0.2, duration: 0.4 }, index + 0.8)
        .to(limitTexts[index], { autoAlpha: 0, y: -24, duration: 0.3 }, index + 0.7);
    }
  });
  limitsTimeline
    .fromTo(select(".lp-limit-rule"), { scaleY: 0 }, { scaleY: 1, duration: limits.length, ease: "none" }, 0)
    .to({}, { duration: 0.5 });

  gsap
    .timeline({
      defaults: { ease: "none" },
      scrollTrigger: { trigger: select(".lp-cta-area")[0], start: "top top", end: "bottom bottom", scrub: 0.6 },
    })
    .fromTo(select(".lp-backdrop img"), { scale: 1.3 }, { scale: 1, duration: 1.6 }, 0)
    .fromTo(
      select(".lp-arch"),
      { clipPath: "circle(0% at 50% 100%)" },
      { clipPath: "circle(150% at 50% 100%)", duration: 1.2, ease: "power1.in" },
      0,
    )
    .fromTo(pose, { ...AWAY_POSE }, { ...CLOSING_POSE, duration: 1.2, ease: "power2.out", immediateRender: false }, 0.6)
    .fromTo(
      select(".lp-arch .lp-char"),
      { yPercent: 110 },
      { yPercent: 0, duration: 0.5, stagger: 0.02, ease: "power3.out" },
      0.8,
    )
    .fromTo(
      select(".lp-arch .lp-script"),
      { autoAlpha: 0, xPercent: -8 },
      { autoAlpha: 1, xPercent: 0, duration: 0.4, ease: "power2.out" },
      1.2,
    )
    .fromTo(select(".lp-cta-actions"), { autoAlpha: 0, y: 20 }, { autoAlpha: 1, y: 0, duration: 0.4 }, 1.4)
    .to({}, { duration: 0.4 });

  ScrollTrigger.create({
    trigger: root,
    start: "top top",
    end: "bottom bottom",
    onUpdate: (self) => {
      gsap.set(select(".lp-rail-fill"), { scaleY: self.progress });
      const hide = self.direction === 1 && self.scroll() > 120;
      gsap.to(select(".lp-nav"), { yPercent: hide ? -100 : 0, duration: 0.4, ease: "power2.out", overwrite: true });
    },
  });
  select("[data-label]").forEach((section) => {
    ScrollTrigger.create({
      trigger: section,
      start: "top center",
      end: "bottom center",
      onToggle: (self) => {
        if (self.isActive) label.textContent = section.dataset.label ?? "";
      },
    });
  });

  function placeRing() {
    const view = scene.blockView();
    root.style.setProperty("--lp-ring-x", `${(view.x + 1) * 50}%`);
    root.style.setProperty("--lp-ring-y", `${(1 - view.y) * 50}%`);
  }
  placeRing();
  ScrollTrigger.addEventListener("refresh", placeRing);

  const magnets = select(".lp-magnetic") as HTMLElement[];
  function pull(event: PointerEvent) {
    const element = event.currentTarget as HTMLElement;
    const box = element.getBoundingClientRect();
    gsap.to(element, {
      x: (event.clientX - box.left - box.width / 2) * 0.3,
      y: (event.clientY - box.top - box.height / 2) * 0.3,
      duration: 0.4,
      ease: "power3.out",
    });
  }
  function release(event: PointerEvent) {
    gsap.to(event.currentTarget, { x: 0, y: 0, duration: 0.7, ease: "elastic.out(1, 0.4)" });
  }
  magnets.forEach((element) => {
    element.addEventListener("pointermove", pull);
    element.addEventListener("pointerleave", release);
  });

  return () => {
    ScrollTrigger.removeEventListener("refresh", placeRing);
    magnets.forEach((element) => {
      element.removeEventListener("pointermove", pull);
      element.removeEventListener("pointerleave", release);
    });
  };
}

// The signed-out landing page: a 3D gavel that stays on screen while the sections scroll under it.
// A visitor who asks for reduced motion gets the same content as a plain page with a still gavel.
export function Landing() {
  const { isSignedIn } = useAuth();
  const rootRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const root = rootRef.current;
    const canvas = canvasRef.current;
    if (!root || !canvas) return;
    gsap.registerPlugin(ScrollTrigger);

    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let cancelled = false;
    let scene: GavelScene | null = null;
    let lenis: Lenis | null = null;
    let context: gsap.Context | null = null;
    let removeListeners = () => {};
    const tick = (time: number) => lenis?.raf(time * 1000);
    const onPointer = (event: PointerEvent) => {
      scene?.setPointer((event.clientX / window.innerWidth) * 2 - 1, (event.clientY / window.innerHeight) * 2 - 1);
    };

    if (still) root.classList.add("lp-still");
    import("./gavel-scene")
      .then(({ createGavelScene }) => {
        if (cancelled) return;
        scene = createGavelScene(canvas, still);
        if (still) {
          Object.assign(scene.pose, HERO_POSE);
          return;
        }
        const activeScene = scene;
        const activeLenis = new Lenis();
        lenis = activeLenis;
        activeLenis.on("scroll", ScrollTrigger.update);
        gsap.ticker.add(tick);
        gsap.ticker.lagSmoothing(0);
        window.addEventListener("pointermove", onPointer);
        context = gsap.context(() => {
          removeListeners = buildScenes(root, activeScene, activeLenis);
        }, root);
      })
      .catch(() => root.classList.add("lp-still"));

    return () => {
      cancelled = true;
      removeListeners();
      context?.revert();
      gsap.ticker.remove(tick);
      window.removeEventListener("pointermove", onPointer);
      lenis?.destroy();
      scene?.dispose();
      root.classList.remove("lp-still");
    };
  }, []);

  return (
    <div className="lp" ref={rootRef}>
      <div className="lp-loader" aria-hidden="true">
        <span className="lp-count">00</span>
      </div>
      <canvas className="lp-canvas" ref={canvasRef} aria-hidden="true" />

      <header className="lp-nav">
        <Link href="/landing" className="lp-brand">
          Jurix
        </Link>
        <nav aria-label="Account">
          {isSignedIn ? (
            <Link href="/research">Start research</Link>
          ) : (
            <>
              <Link href="/authentication/sign-in">Sign in</Link>
              <Link href="/authentication/sign-up">Create account</Link>
            </>
          )}
        </nav>
      </header>

      <div className="lp-rail" aria-hidden="true">
        <span className="lp-rail-track">
          <span className="lp-rail-fill" />
        </span>
        <span className="lp-rail-label">Jurix</span>
      </div>

      <main>
        <section className="lp-hero-area" data-label="Jurix">
          <div className="lp-screen">
            <div className="lp-wordmark" aria-hidden="true">
              <div className="lp-wordmark-inner">
                {[..."JURIX"].map((character) => (
                  <span key={character} className="lp-char">
                    {character}
                  </span>
                ))}
              </div>
            </div>
            <p className="lp-corner lp-corner-left">
              Legal research
              <br />
              Indiana and federal law
            </p>
            <p className="lp-corner lp-corner-right">
              Not legal advice
              <br />
              Scroll
            </p>
            <div className="lp-ring" aria-hidden="true" />
            <div className="lp-statement">
              <h1 className="lp-headline">
                <Split text="Plain answers," />
                <span className="lp-script">cited</span>
                <Split text="from the actual law" />
              </h1>
              <p className="lp-lede">
                Describe your situation. Jurix explains the statutes and court opinions that apply, with a
                citation on every sentence.
              </p>
            </div>
          </div>
        </section>

        <section className="lp-steps-area" data-label="How it works" aria-label="How research works">
          <div className="lp-screen">
            <div className="lp-steps">
              <p className="lp-counter" aria-hidden="true">
                <span>0</span>
                <span className="lp-digit-window">
                  <span className="lp-digits">
                    <span>1</span>
                    <span>2</span>
                    <span>3</span>
                    <span>4</span>
                  </span>
                </span>
                <span className="lp-counter-total">/ 04</span>
              </p>
              <ol className="lp-step-list">
                {STEPS.map((step) => (
                  <li key={step.title} className="lp-step">
                    <h2>{step.title}</h2>
                    <p>{step.text}</p>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        <section className="lp-sources" data-label="Sources">
          <div className="lp-sources-intro">
            <h2 className="lp-title lp-rise">
              <Split text="Every sentence," />
              <span className="lp-script">traced</span>
            </h2>
            <p className="lp-body lp-reveal">
              An answer is only as good as what it stands on. Each citation opens the source at the exact
              passage, so you can read the law yourself.
            </p>
          </div>
          <div className="lp-sources-visual">
            <div className="lp-frame lp-frame-arch">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/landing/shelf.jpg" alt="Shelves of old bound law reports" loading="lazy" />
              <span className="lp-caption">Rare books, Indiana Supreme Court Law Library</span>
            </div>
            <figure className="lp-quote" data-drift="70">
              <figcaption>
                <span>Example</span>
                <span>IC 32-31-3-14 · Notice of damages; refund of remaining deposits</span>
              </figcaption>
              <blockquote>
                <mark className="lp-mark">Not more than forty-five (45) days after the termination of occupancy,</mark>{" "}
                a landlord shall mail to a tenant{" "}
                <mark className="lp-mark">an itemized list of damages claimed</mark> for which the security deposit
                may be used under section 13 of this chapter.
              </blockquote>
              <p className="lp-answer">
                Your landlord has 45 days after you move out to mail you an itemized list of the damages they are
                claiming. <span className="lp-cite">1</span>
              </p>
            </figure>
          </div>
        </section>

        <div className="lp-band" aria-hidden="true">
          <div className="lp-band-track">
            {BAND}
            {BAND}
            {BAND}
          </div>
        </div>

        <section className="lp-limits-area" data-label="Limits" aria-label="What Jurix will and will not do">
          <div className="lp-screen">
            <div className="lp-limit-frame lp-frame-arch">
              {LIMITS.map((limit) => (
                <figure key={limit.title} className="lp-limit-image">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={limit.image} alt="" loading="lazy" />
                  <figcaption className="lp-caption">{limit.caption}</figcaption>
                </figure>
              ))}
            </div>
            <div className="lp-limits">
              <p className="lp-eyebrow lp-limit-count">
                <span aria-hidden="true">
                  0
                  <span className="lp-limit-window">
                    <span className="lp-limit-digits">
                      {LIMITS.map((limit, index) => (
                        <span key={limit.title}>{index + 1}</span>
                      ))}
                    </span>
                  </span>{" "}
                  / 0{LIMITS.length}
                </span>
              </p>
              <div className="lp-limit-list">
                <span className="lp-limit-rule" aria-hidden="true" />
                {LIMITS.map((limit) => (
                  <h2 key={limit.title} className="lp-limit">
                    {limit.title}
                  </h2>
                ))}
              </div>
              <div className="lp-limit-texts">
                {LIMITS.map((limit) => (
                  <p key={limit.title} className="lp-limit-text">
                    {limit.text}
                  </p>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="lp-cta-area" data-label="Begin">
          <div className="lp-screen">
            <div className="lp-backdrop" aria-hidden="true">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/landing/courtroom.jpg" alt="" loading="lazy" />
            </div>
            <p className="lp-question">So, what happened?</p>
            <div className="lp-arch">
              <h2 className="lp-title">
                <Split text="Tell Jurix" />
                <span className="lp-script">in your own words</span>
              </h2>
              <div className="lp-cta-actions">
                {isSignedIn ? (
                  <Link href="/research" className="lp-button lp-magnetic">
                    Start research
                  </Link>
                ) : (
                  <>
                    <Link href="/authentication/sign-up" className="lp-button lp-magnetic">
                      Create account
                    </Link>
                    <Link href="/authentication/sign-in" className="lp-link">
                      Sign in
                    </Link>
                  </>
                )}
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="lp-footer">
        <p>Jurix is not a lawyer and this is not legal advice. Photographs: Indiana Supreme Court, CC0, via Wikimedia Commons.</p>
        <Link href="/terms">Read the research terms</Link>
      </footer>
    </div>
  );
}
