"use client";

import Image from "next/image";
import { useRef, useState } from "react";
import { StreetGuide } from "./StreetGuide";

// The last three frames reuse one background so the viewer's position stays fixed.
const photos: { scene: string; pose?: string; label: string; alt: string }[] = [
  { scene: "front", label: "Front & meter", alt: "Person photographing the front of a parked car and the meter." },
  { scene: "rear-right", label: "Rear & curb", alt: "Person photographing the car from the rear passenger side and the curb." },
  { scene: "wide-street", pose: "ahead", label: "Signs ahead", alt: "In front of the car, the person points a phone toward the street signs." },
  { scene: "wide-street", pose: "behind-right", label: "Right curb", alt: "Behind the right rear corner, the person faces outward with a phone." },
  { scene: "wide-street", pose: "behind-left", label: "Left approach", alt: "Behind the left rear corner, the person turns toward the surroundings with a phone." },
];

export function IntakeIntroduction() {
  const strip = useRef<HTMLDivElement>(null);
  const [current, setCurrent] = useState(0);

  function showPhoto(index: number) {
    const element = strip.current;
    if (element) element.scrollTo({ left: index * element.clientWidth });
  }

  return (
    <section className="intake-introduction guide-cover" aria-labelledby="intake-title">
      <div className="curbside-copy">
        <span className="curbside-kicker">Curbside photo guide</span>
        <h2 id="intake-title">Photograph the ticket and the area right away.</h2>
        <p className="curbside-intro">
          Get both sides of the ticket and clear photos of the area around your car. You can review them later and keep only the ones that accurately support your statement.
        </p>
      </div>
      <div className="curbside-gallery">
        <div
          className="curbside-strip"
          id="curbside-illustrations"
          ref={strip}
          role="group"
          aria-label="Photo guide illustrations"
          tabIndex={0}
          onScroll={event => {
            const { scrollLeft, clientWidth } = event.currentTarget;
            if (clientWidth) setCurrent(Math.max(0, Math.min(photos.length - 1, Math.round(scrollLeft / clientWidth))));
          }}
        >
          {photos.map(({ scene, pose, label, alt }, index) => (
            <div className="curbside-frame" key={pose ?? scene}>
              <Image
                src={`/images/curbside/${scene}.webp`}
                alt={alt}
                width={1200}
                height={800}
                sizes="(min-width: 1024px) 460px, (min-width: 600px) 48vw, 100vw"
                loading={index === 0 ? "eager" : "lazy"}
              />
              {pose && (
                <Image
                  className="curbside-position"
                  src={`/images/curbside/${pose}.webp`}
                  alt=""
                  fill
                  sizes="(min-width: 1024px) 460px, (min-width: 600px) 48vw, 100vw"
                />
              )}
              <span className="curbside-angle-pill" aria-hidden="true">
                0{index + 1} · {label}
              </span>
            </div>
          ))}
        </div>
        <div className="curbside-arrows">
          <span className="curbside-count" role="status" aria-atomic="true">
            Illustration {current + 1} of {photos.length}
          </span>
          <button
            type="button"
            aria-label="Previous illustration"
            aria-controls="curbside-illustrations"
            disabled={current === 0}
            onClick={() => showPhoto(current - 1)}
          >
            ‹
          </button>
          <button
            type="button"
            aria-label="Next illustration"
            aria-controls="curbside-illustrations"
            disabled={current === photos.length - 1}
            onClick={() => showPhoto(current + 1)}
          >
            ›
          </button>
        </div>
      </div>
      <StreetGuide />
    </section>
  );
}
