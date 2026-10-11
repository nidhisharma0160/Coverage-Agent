"use client";

import { MotionConfig } from "motion/react";
import type { ReactNode } from "react";

// reducedMotion="user": when the OS "reduce motion" setting is on, Motion
// skips transform/layout animation site-wide (opacity fades still run).
// Components with looping motion also check useReducedMotion() and stop
// looping entirely.
export function MotionProvider({ children }: { children: ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>;
}
